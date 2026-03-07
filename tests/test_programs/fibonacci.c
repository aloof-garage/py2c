/* Fibonacci: both recursive and iterative */
#include <stdio.h>

/* Recursive (slow but tests recursion correctly) */
long fib_recursive(int n) {
    if (n <= 1) return n;
    return fib_recursive(n - 1) + fib_recursive(n - 2);
}

/* Iterative (fast) */
long fib_iterative(int n) {
    if (n <= 1) return n;
    long a = 0, b = 1, c;
    int i;
    for (i = 2; i <= n; i++) {
        c = a + b;
        a = b;
        b = c;
    }
    return b;
}

int main(void) {
    int i;
    printf("Fibonacci sequence (iterative):\n");
    for (i = 0; i <= 20; i++) {
        printf("fib(%2d) = %ld\n", i, fib_iterative(i));
    }

    printf("\nVerify recursive matches iterative:\n");
    for (i = 0; i <= 10; i++) {
        long r = fib_recursive(i);
        long it = fib_iterative(i);
        printf("fib(%d): recursive=%ld, iterative=%ld, match=%s\n",
               i, r, it, (r == it) ? "YES" : "NO");
    }

    return 0;
}
