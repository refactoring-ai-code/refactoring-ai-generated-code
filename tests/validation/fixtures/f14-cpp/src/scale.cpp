#include "normalize.hpp"
#include <zlib.h>

int scale(int value) {
    return value + (zlibVersion()[0] != '\0' ? 1 : 0);
}

double scale(double value) {
    return value * 2.0;
}
