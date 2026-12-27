/*
 * Speed test: reads every INA228 conversion (84 us) and streams them over USB.
 *
 * Each sample is a little-endian 32-bit word: a 12-bit counter above the 20-bit shunt reading.
 * Send any character to start.
 */
#include <hardware/structs/i2c.h>
#include <zephyr/device.h>
#include <zephyr/drivers/gpio.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/byteorder.h>
#include <zephyr/sys/ring_buffer.h>

#define REG_ADC_CONFIG 0x01
#define REG_VSHUNT     0x04
#define REG_DIAG_ALRT  0x0b

#define ADC_SHUNT_84US 0xA040		/* shunt only, continuous */
#define ALERT_ON_READY 0x4000

static const struct i2c_dt_spec sensor = {
	.bus = DEVICE_DT_GET(DT_NODELABEL(i2c1)),
	.addr = DT_REG_ADDR(DT_NODELABEL(ina228)),
};
static const struct gpio_dt_spec alert = GPIO_DT_SPEC_GET(DT_PATH(zephyr_user), alert_gpios);
static const struct device *const usb = DEVICE_DT_GET(DT_NODELABEL(usb_serial));

RING_BUF_DECLARE(samples, 16384);	/* 0.3 s, for a PC that pauses */
K_SEM_DEFINE(start, 0, 1);

/*
 * A conversion is ready. Collect the previous one, which arrived long ago, and request this one.
 * Zephyr's I2C driver needs about 84 us of processor time for the same work, so it only sets up the bus.
 * The sensor remembers its register, so a reading is 4 bytes, or 38 us at 1 MHz.
 */
static void on_alert(const struct device *port, struct gpio_callback *callback, gpio_port_pins_t pins)
{
	static uint32_t count, first = 1;
	i2c_hw_t *bus = i2c1_hw;

	if (bus->rxflr == 3) {
		uint32_t raw = (bus->data_cmd & 0xff) << 12;

		raw |= (bus->data_cmd & 0xff) << 4;
		raw |= (bus->data_cmd & 0xff) >> 4;

		uint32_t word = sys_cpu_to_le32(count << 20 | raw);

		ring_buf_put(&samples, (uint8_t *)&word, sizeof(word));
	} else if (!first) {		/* bus error: the gap in the counter shows it */
		while (bus->rxflr) {
			(void)bus->data_cmd;
		}
		(void)bus->clr_tx_abrt;
	}
	count += !first;
	first = 0;
	bus->data_cmd = I2C_IC_DATA_CMD_CMD_BITS;
	bus->data_cmd = I2C_IC_DATA_CMD_CMD_BITS;
	bus->data_cmd = I2C_IC_DATA_CMD_CMD_BITS | I2C_IC_DATA_CMD_STOP_BITS;
	if (count % 16 == 0) {		/* one full USB packet */
		uart_irq_tx_enable(usb);
	}
}

static void on_usb(const struct device *dev, void *unused)
{
	while (uart_irq_update(dev) && uart_irq_is_pending(dev)) {
		if (uart_irq_rx_ready(dev)) {
			uint8_t byte;

			while (uart_fifo_read(dev, &byte, 1) == 1) {
				k_sem_give(&start);
			}
		}
		if (uart_irq_tx_ready(dev)) {
			uint8_t *data;
			uint32_t size = ring_buf_get_claim(&samples, &data, 1024);
			int sent = size ? uart_fifo_fill(dev, data, size) : 0;

			ring_buf_get_finish(&samples, MAX(sent, 0));
			if (size == 0) {
				uart_irq_tx_disable(dev);
			}
		}
	}
}

static int write_register(uint8_t reg, uint16_t value)
{
	uint8_t bytes[] = {reg, value >> 8, value & 0xff};

	return i2c_write_dt(&sensor, bytes, sizeof(bytes));
}

int main(void)
{
	static struct gpio_callback callback;
	const uint8_t reg = REG_VSHUNT;

	uart_irq_callback_set(usb, on_usb);
	uart_irq_rx_enable(usb);
	k_sem_take(&start, K_FOREVER);

	write_register(REG_DIAG_ALRT, ALERT_ON_READY);
	write_register(REG_ADC_CONFIG, ADC_SHUNT_84US);
	i2c_write_dt(&sensor, &reg, 1);	/* the sensor remembers this register for all later reads */

	/* From here on, on_alert() owns the bus. */
	i2c1_hw->intr_mask = 0;
	i2c1_hw->enable = 1;
	gpio_pin_configure_dt(&alert, GPIO_INPUT | GPIO_PULL_UP);
	gpio_init_callback(&callback, on_alert, BIT(alert.pin));
	gpio_add_callback(alert.port, &callback);
	gpio_pin_interrupt_configure_dt(&alert, GPIO_INT_EDGE_TO_ACTIVE);
	return 0;
}
