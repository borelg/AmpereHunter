#include "capture.h"

#include <hardware/dma.h>
#include <hardware/pio.h>
#include <hardware/structs/i2c.h>
#include <hardware/structs/timer.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/misc/pio_rpi_pico/pio_rpi_pico.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/byteorder.h>

#define REG_CONFIG       0x00
#define REG_ADC_CONFIG   0x01
#define REG_VSHUNT       0x04
#define REG_VBUS         0x05
#define REG_DIAG_ALRT    0x0b
#define REG_MANUFACTURER 0x3e
#define REG_DEVICE       0x3f

#define ADC_SHUNT_84US 0xa040		/* shunt only, continuous */
#define ADC_BUS_1MS    0x9a00		/* supply voltage only, continuous */
#define ALERT_ON_READY 0x4000

#define PIN_Q2         14
#define PIN_Q1         15
#define PIN_COMPARATOR 29
#define PIN_OUTPUT     8		/* and the next three */

/*
 * One frame covers 2.56 ms: 256 readings of the eight logic inputs, and the 30 or so current samples that
 * ended in that time. See README.md for the format.
 */
#define LOGIC_US    10
#define FRAME_LOGIC 256
#define FRAME_US    (FRAME_LOGIC * LOGIC_US)
#define MAX_SAMPLES 40
#define LOGIC_RING  8192		/* 82 ms, a power of two */

static const struct i2c_dt_spec sensor = {
	.bus = DEVICE_DT_GET(DT_NODELABEL(i2c1)),
	.addr = DT_REG_ADDR(DT_NODELABEL(ina228)),
};
static const struct gpio_dt_spec alert = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), alert_gpios);
static const struct device *const pins = DEVICE_DT_GET(DT_NODELABEL(gpio0));

static PIO pio;
static size_t trip_sm, logic_sm;
static pio_sm_config logic_config;
static uint logic_program;
static int dma[2];
static uint8_t logic_ring[LOGIC_RING] __aligned(LOGIC_RING);

static struct ranges ranges;
static enum range mosfets;		/* the range they are set to */
static bool armed;			/* the comparator may turn Q1 on */

static struct ring_buf *output;
static void (*on_frame)(void);
static struct header {
	uint8_t magic[2], type, count;
	uint32_t number;
} header = {.magic = {'A', 'H'}};
static uint32_t samples[MAX_SAMPLES];
static uint32_t frame_start, lost;

static struct conversion previous;	/* its result is on its way over I2C */
static uint32_t previous_end;		/* logic reading at which it ended, within the frame */
static uint32_t conversions;
static struct totals totals;

/* --- MOSFETs and comparator --- */

/* Waits for the comparator, then turns Q1 on without help from the processor */
static void start_trip_program(void)
{
	static uint16_t code[4];
	const struct pio_program program = {.instructions = code, .length = ARRAY_SIZE(code), .origin = -1};

	code[0] = pio_encode_pull(false, true);		/* armed by the program */
	code[1] = pio_encode_wait_pin(false, 0);	/* comparator low: over the threshold */
	code[2] = pio_encode_set(pio_pins, 1);		/* Q1 on: high range */
	code[3] = pio_encode_push(false, false);	/* tell the program */

	uint at = pio_add_program(pio, &program);
	pio_sm_config config = pio_get_default_sm_config();

	sm_config_set_wrap(&config, at, at + 3);
	sm_config_set_in_pins(&config, PIN_COMPARATOR);
	sm_config_set_set_pins(&config, PIN_Q1, 1);
	pio_sm_set_pins_with_mask(pio, trip_sm, BIT(PIN_Q1), BIT(PIN_Q1));
	pio_sm_set_consecutive_pindirs(pio, trip_sm, PIN_Q1, 1, true);
	pio_gpio_init(pio, PIN_Q1);
	pio_sm_init(pio, trip_sm, at, &config);
	pio_sm_set_enabled(pio, trip_sm, true);
}

static bool take_trip(void)
{
	if (pio_sm_is_rx_fifo_empty(pio, trip_sm)) {
		return false;
	}
	(void)pio_sm_get(pio, trip_sm);
	armed = false;
	return true;
}

static void set_mosfets(enum range to)
{
	if (to == HIGH) {
		gpio_pin_set_raw(pins, PIN_Q2, 1);
		pio_sm_exec(pio, trip_sm, pio_encode_set(pio_pins, 1));
	} else {
		if (mosfets == HIGH) {
			pio_sm_exec(pio, trip_sm, pio_encode_set(pio_pins, 0));
			if (!armed) {
				pio_sm_put(pio, trip_sm, 0);
				armed = true;
			}
		}
		gpio_pin_set_raw(pins, PIN_Q2, to == MEDIUM);
	}
	mosfets = to;
}

/* --- Logic inputs: programmable I/O reads them, DMA stores them, both without the processor --- */

static void prepare_logic(void)
{
	static uint16_t code[1];
	const struct pio_program program = {.instructions = code, .length = 1, .origin = -1};

	code[0] = pio_encode_in(pio_pins, 8);
	logic_program = pio_add_program(pio, &program);
	logic_config = pio_get_default_sm_config();
	sm_config_set_wrap(&logic_config, logic_program, logic_program);
	sm_config_set_in_pins(&logic_config, 0);
	sm_config_set_in_shift(&logic_config, true, true, 32);
	sm_config_set_fifo_join(&logic_config, PIO_FIFO_JOIN_RX);
	sm_config_set_clkdiv_int_frac(&logic_config, sys_clock_hw_cycles_per_sec() / (1000000 / LOGIC_US), 0);
	dma[0] = dma_claim_unused_channel(true);
	dma[1] = dma_claim_unused_channel(true);
}

static void start_logic(void)
{
	pio_sm_init(pio, logic_sm, logic_program, &logic_config);	/* also empties its buffers */
	for (int i = 1; i >= 0; i--) {			/* two channels restart each other forever */
		dma_channel_config config = dma_channel_get_default_config(dma[i]);

		channel_config_set_read_increment(&config, false);
		channel_config_set_write_increment(&config, true);
		channel_config_set_ring(&config, true, LOG2(LOGIC_RING));
		channel_config_set_dreq(&config, pio_get_dreq(pio, logic_sm, false));
		channel_config_set_chain_to(&config, dma[!i]);
		channel_config_set_irq_quiet(&config, true);
		dma_channel_configure(dma[i], &config, logic_ring, &pio->rxf[logic_sm],
				      LOGIC_RING / 4 * 1024, i == 0);
	}
	frame_start = timer_hw->timerawl;
	pio_sm_set_enabled(pio, logic_sm, true);
}

static void stop_logic(void)
{
	pio_sm_set_enabled(pio, logic_sm, false);
	for (int i = 0; i < 2; i++) {			/* first, so that neither restarts the other */
		hw_clear_bits(&dma_hw->ch[dma[i]].al1_ctrl, DMA_CH0_CTRL_TRIG_EN_BITS);
	}
	dma_channel_abort(dma[0]);
	dma_channel_abort(dma[1]);
}

/* --- Digital outputs --- */

static enum output_state outputs[OUTPUTS];
static bool recording;			/* frame_start is valid, and the stream has not ended */

/* Off is high impedance, without pull resistors: the target does not notice the connection */
static void set_output(int i, enum output_state state)
{
	static const gpio_flags_t flags[] = {
		[OFF] = GPIO_INPUT, [LOW_LEVEL] = GPIO_OUTPUT_LOW, [HIGH_LEVEL] = GPIO_OUTPUT_HIGH};

	gpio_pin_configure(pins, PIN_OUTPUT + i, flags[state]);
	outputs[i] = state;
}

void capture_output(int i, enum output_state state)
{
	unsigned int key = irq_lock();

	set_output(i, state);
	if (!recording) {
		irq_unlock(key);
		return;
	}

	/* An event: the number is the logic reading at which it happened, the count holds all four states */
	struct header event = {.magic = {'A', 'H'}, .type = 2, .number = header.number * FRAME_LOGIC +
			       (timer_hw->timerawl - frame_start) / LOGIC_US};
	bool sent = false;

	for (int k = 0; k < OUTPUTS; k++) {
		event.count |= outputs[k] << 2 * k;
	}
	for (int tries = 0; !sent && recording && tries < 100; tries++) {	/* a full buffer empties within 1 s */
		sent = ring_buf_space_get(output) >= sizeof(event);
		if (sent) {
			ring_buf_put(output, (uint8_t *)&event, sizeof(event));
		} else {
			irq_unlock(key);
			k_msleep(10);
			key = irq_lock();
		}
	}
	lost += !sent;
	irq_unlock(key);
}

enum output_state capture_output_state(int i)
{
	return outputs[i];
}

/* --- Samples --- */

static void send_frame(void)
{
	uint32_t size = sizeof(header) + FRAME_LOGIC + header.count * sizeof(samples[0]);

	if (ring_buf_space_get(output) >= size) {
		ring_buf_put(output, (uint8_t *)&header, sizeof(header));
		ring_buf_put(output, &logic_ring[header.number * FRAME_LOGIC % LOGIC_RING], FRAME_LOGIC);
		ring_buf_put(output, (uint8_t *)samples, header.count * sizeof(samples[0]));
	} else {
		lost++;				/* the PC sees a gap in the numbers */
	}
	on_frame();
	header.number++;
	header.count = 0;
	frame_start += FRAME_US;
}

static int32_t collect(bool *good)
{
	i2c_hw_t *bus = i2c1_hw;
	uint32_t raw = 0;

	*good = bus->rxflr == 3;
	if (*good) {
		raw = (bus->data_cmd & 0xff) << 24;
		raw |= (bus->data_cmd & 0xff) << 16;
		raw |= (bus->data_cmd & 0xff) << 8;
	} else {
		while (bus->rxflr) {
			(void)bus->data_cmd;
		}
		(void)bus->clr_tx_abrt;
	}
	return (int32_t)raw >> 12;
}

/*
 * A conversion is ready. Collect the previous one, which arrived long ago, and request this one.
 * Zephyr's I2C driver needs about 84 us of processor time for the same work, so it only sets up the bus.
 * The sensor remembers its register, so a reading is 4 bytes, or 38 us at 1 MHz.
 */
static void on_alert(const struct device *port, struct gpio_callback *callback, gpio_port_pins_t which)
{
	i2c_hw_t *bus = i2c1_hw;
	uint32_t now = timer_hw->timerawl;
	struct conversion current = ranges_conversion(&ranges, take_trip());

	if (conversions++) {
		bool good;
		int32_t raw = collect(&good);

		if (!good) {
			previous.status = UNUSABLE;
		}
		ranges_result(&ranges, &previous, raw);
		if (!output) {
			if (previous.status == VALID && previous.range == ranges.lowest) {
				totals.sum += raw;
				totals.count++;
			}
		} else if (header.count < MAX_SAMPLES) {
			samples[header.count++] = previous_end << 24 | previous.status << 22 |
						  previous.range << 20 | (raw & 0xfffff);
		}
	}
	bus->data_cmd = I2C_IC_DATA_CMD_CMD_BITS;
	bus->data_cmd = I2C_IC_DATA_CMD_CMD_BITS;
	bus->data_cmd = I2C_IC_DATA_CMD_CMD_BITS | I2C_IC_DATA_CMD_STOP_BITS;

	if (ranges.now != mosfets) {
		set_mosfets(ranges.now);
	}
	if (output) {
		while (now - frame_start >= FRAME_US) {
			send_frame();
		}
		previous_end = (now - frame_start) * 6554 >> 16;	/* divided by LOGIC_US */
	}
	previous = current;
}

/* --- Control --- */

static int write_register(uint8_t reg, uint16_t value)
{
	uint8_t bytes[] = {reg, value >> 8, value & 0xff};

	return i2c_write_dt(&sensor, bytes, sizeof(bytes));
}

static int read_register(uint8_t reg)
{
	uint8_t bytes[2];
	int error = i2c_write_read_dt(&sensor, &reg, 1, bytes, sizeof(bytes));

	return error ? error : sys_get_be16(bytes);
}

void capture_init(void)
{
	static struct gpio_callback callback;

	/* Until here, the pull-up on Q1's gate line has kept Q1 on, so the target is always supplied */
	gpio_pin_configure(pins, PIN_Q2, GPIO_OUTPUT_HIGH);
	gpio_pin_configure(pins, PIN_COMPARATOR, GPIO_INPUT | GPIO_PULL_UP);
	pio = pio_rpi_pico_get_pio(DEVICE_DT_GET(DT_NODELABEL(capture_pio)));
	pio_rpi_pico_allocate_sm(DEVICE_DT_GET(DT_NODELABEL(capture_pio)), &trip_sm);
	pio_rpi_pico_allocate_sm(DEVICE_DT_GET(DT_NODELABEL(capture_pio)), &logic_sm);
	start_trip_program();
	prepare_logic();
	capture_inputs(0xff);
	for (int i = 0; i < OUTPUTS; i++) {
		set_output(i, OFF);
	}

	gpio_pin_configure_dt(&alert, GPIO_INPUT | GPIO_PULL_UP);
	gpio_init_callback(&callback, on_alert, BIT(alert.pin));
	gpio_add_callback(alert.port, &callback);
}

int capture_init_sensor(void)
{
	if (read_register(REG_MANUFACTURER) != 0x5449 || read_register(REG_DEVICE) >> 4 != 0x228) {
		return -ENODEV;
	}
	return write_register(REG_CONFIG, 0);		/* +-163.84 mV */
}

void capture_inputs(uint8_t used)
{
	/* A pull-down on a connected input would draw current from the target, and the meter would count it */
	for (int i = 0; i < 8; i++) {
		gpio_pin_configure(pins, i, GPIO_INPUT | (used & BIT(i) ? 0 : GPIO_PULL_DOWN));
	}
}

int32_t capture_supply(void)
{
	const uint8_t reg = REG_VBUS;
	uint8_t bytes[3];
	int error = write_register(REG_ADC_CONFIG, ADC_BUS_1MS);

	k_msleep(5);
	error = error ? error : i2c_write_read_dt(&sensor, &reg, 1, bytes, sizeof(bytes));
	return error ? -EIO : (int32_t)((sys_get_be24(bytes) >> 4) * 3125LL / 16);
}

int capture_start(const struct calibration *cal, int32_t supply_uv, enum range lowest, bool locked,
		  struct ring_buf *out, void (*notify)(void))
{
	const uint8_t reg = REG_VSHUNT;

	ranges_start(&ranges, cal, supply_uv, lowest, locked);
	conversions = lost = 0;
	totals = (struct totals){0};
	header.type = header.count = header.number = 0;
	output = out;
	on_frame = notify;

	if (write_register(REG_DIAG_ALRT, ALERT_ON_READY) || write_register(REG_ADC_CONFIG, ADC_SHUNT_84US) ||
	    i2c_write_dt(&sensor, &reg, 1)) {		/* the sensor remembers this register */
		return -EIO;
	}
	if (output) {
		start_logic();
		recording = true;
	}
	/* From here on, on_alert() owns the bus */
	i2c1_hw->intr_mask = 0;
	i2c1_hw->enable = 1;
	return gpio_pin_interrupt_configure_dt(&alert, GPIO_INT_EDGE_TO_ACTIVE);
}

uint32_t capture_stop(void)
{
	recording = false;
	gpio_pin_interrupt_configure_dt(&alert, GPIO_INT_DISABLE);
	k_busy_wait(100);				/* the last reading */
	(void)collect(&(bool){0});
	set_mosfets(HIGH);				/* the safe range while nobody is looking */
	if (output) {
		stop_logic();
		header.type = 1;			/* end of the stream */
		header.count = 0;
		for (int i = 0; i < 100 && ring_buf_space_get(output) < sizeof(header); i++) {
			k_msleep(10);
		}
		ring_buf_put(output, (uint8_t *)&header, sizeof(header));
		on_frame();
	}
	return lost;
}

uint32_t capture_conversions(void)
{
	return conversions;
}

enum range capture_range(void)
{
	return ranges.now;
}

struct totals capture_totals(void)
{
	unsigned int key = irq_lock();
	struct totals now = totals;

	totals = (struct totals){0};
	irq_unlock(key);
	return now;
}
