#include "normalize.hpp"
extern "C" int genesis_enabled(int enabled) {
    return normalize(enabled != 0) ? 1 : 0;
}
