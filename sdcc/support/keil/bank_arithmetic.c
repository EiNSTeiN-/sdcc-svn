/* Volatile operands keep the five 16-bit operations out of constant
   folding. Direct simulator entries use a normal return even in huge. */
#ifdef __SDCC_MODEL_HUGE
__sfr __at(0xb1) PSBANK;
#endif

volatile __xdata __at(0x47fe) unsigned int factor;

unsigned int quotient(unsigned int n) __nonbanked { return n / factor; }
unsigned int remainder(unsigned int n) __nonbanked { return n % factor; }
unsigned int product(unsigned int n) __nonbanked { return n * factor; }
int signed_quotient(int n) __nonbanked { return n / (int)factor; }
int signed_remainder(int n) __nonbanked { return n % (int)factor; }

void main(void) {}
