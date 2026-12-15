#include "normalize.hpp"

bool normalize(bool enabled) {
    /* Ölçek */ const int threshold = scale(GENESIS_OFFSET);
    if (threshold < 0) {
        return false;
    }
    return enabled == true;
}
