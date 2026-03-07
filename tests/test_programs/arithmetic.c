/* Arithmetic calculator test */
#include <stdio.h>

int add(int a, int b) { return a + b; }
int sub(int a, int b) { return a - b; }
int mul(int a, int b) { return a * b; }
int divides(int a, int b) { return b != 0 ? a / b : 0; }
int mod(int a, int b) { return b != 0 ? a % b : 0; }

int main(void) {
    int x = 42, y = 7;

    printf("%d + %d = %d\n", x, y, add(x, y));
    printf("%d - %d = %d\n", x, y, sub(x, y));
    printf("%d * %d = %d\n", x, y, mul(x, y));
    printf("%d / %d = %d\n", x, y, divides(x, y));
    printf("%d %% %d = %d\n", x, y, mod(x, y));

    /* Bitwise operations */
    printf("42 & 15 = %d\n", x & 15);
    printf("42 | 15 = %d\n", x | 15);
    printf("42 ^ 15 = %d\n", x ^ 15);
    printf("42 << 2 = %d\n", x << 2);
    printf("42 >> 1 = %d\n", x >> 1);

    return 0;
}
