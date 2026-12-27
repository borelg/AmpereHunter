/* An unknown value stands for every possible one. CBMC then checks each claim for all of them at once. */
#include <stdbool.h>
#include <stdint.h>

#define ANY(type, name)  type name; __CPROVER_havoc_object(&name)
#define ASSUME(what)     __CPROVER_assume(what)
#define PROVE(text, what) __CPROVER_assert(what, text)
#define IMPLIES(a, b)    (!(a) || (b))
