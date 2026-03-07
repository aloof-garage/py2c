/* Recursive factorial */
#include <stdio.h>

long factorial(int n) {
    if (n <= 1) {
        return 1;
    }
    return n * factorial(n - 1);
}

int main(void) {
    int i;
    for (i = 0; i <= 12; i++) {
        printf("%d! = %ld\n", i, factorial(i));
    }
    return 0;
}
