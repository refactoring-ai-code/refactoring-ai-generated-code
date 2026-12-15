#include "normalize.hpp"
#include <cstring>

int main(int argc, char** argv) {
    if (argc != 2) {
        return 2;
    }
    const bool expected = std::strcmp(argv[1], "enabled") == 0;
    const bool value = normalize(expected);
    return value == expected && scale(2.0) == 4.0 && scale(2) == 3 ? 0 : 1;
}
