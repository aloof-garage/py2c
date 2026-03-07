/* Pointer arithmetic and dereferencing */
#include <stdio.h>

void swap(int *a, int *b) {
    int tmp = *a;
    *a = *b;
    *b = tmp;
}

int sum_array(int *arr, int n) {
    int total = 0;
    int i;
    for (i = 0; i < n; i++) {
        total += arr[i];
    }
    return total;
}

int main(void) {
    int x = 10, y = 20;
    int *px = &x, *py = &y;

    printf("Before swap: x=%d, y=%d\n", x, y);
    swap(px, py);
    printf("After swap:  x=%d, y=%d\n", x, y);

    int arr[5] = {1, 2, 3, 4, 5};
    printf("Sum = %d\n", sum_array(arr, 5));

    /* Pointer arithmetic */
    int *p = arr;
    printf("arr[0]=%d, *(p+1)=%d, *(p+4)=%d\n",
           arr[0], *(p + 1), *(p + 4));

    return 0;
}
