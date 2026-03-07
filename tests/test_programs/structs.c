/* Struct usage example */
#include <stdio.h>

struct Point {
    int x;
    int y;
};

struct Rectangle {
    struct Point top_left;
    struct Point bottom_right;
};

int point_distance_sq(struct Point a, struct Point b) {
    int dx = a.x - b.x;
    int dy = a.y - b.y;
    return dx * dx + dy * dy;
}

int rect_area(struct Rectangle *r) {
    int width  = r->bottom_right.x - r->top_left.x;
    int height = r->bottom_right.y - r->top_left.y;
    return width * height;
}

typedef struct {
    char name[32];
    int age;
    float gpa;
} Student;

int main(void) {
    struct Point p1 = {0, 0};
    struct Point p2 = {3, 4};

    printf("Distance squared: %d\n", point_distance_sq(p1, p2));

    struct Rectangle rect;
    rect.top_left.x = 0;
    rect.top_left.y = 0;
    rect.bottom_right.x = 10;
    rect.bottom_right.y = 5;

    printf("Rectangle area: %d\n", rect_area(&rect));

    return 0;
}
