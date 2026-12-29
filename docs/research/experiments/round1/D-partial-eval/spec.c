#include <stdint.h>
#include <string.h>
size_t enc_s(uint8_t*o,const uint8_t*r){ memcpy(o,r+0,4);memcpy(o+4,r+8,8);memcpy(o+12,r+16,8);memcpy(o+20,r+24,4);memcpy(o+24,r+28,8);memcpy(o+32,r+36,2);return 34;}
