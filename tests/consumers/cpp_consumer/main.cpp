#include "mring.h"
#include "mring_zc.h"

#include <cstdint>
#include <cstring>

int main()
{
    mring_t ring;
    mring_zc_t zc;
    mring_zc_lease_t lease;
    std::uint8_t storage[2U * sizeof(std::uint32_t)] = {};
    std::uint8_t zc_storage[2U * sizeof(std::uint32_t)] = {};
    std::uint32_t value = 9U;
    std::uint32_t out = 0U;

    if (mring_init(&ring, storage, sizeof(storage), 2U, sizeof(std::uint32_t)) != MRING_OK) {
        return 1;
    }
    if (mring_push(&ring, &value) != MRING_OK) {
        return 1;
    }
    if (mring_pop(&ring, &out) != MRING_OK) {
        return 1;
    }
    if (out != value || mring_zc_init(&zc, zc_storage, sizeof(zc_storage), 2U,
            sizeof(std::uint32_t), 1002U) != MRING_ZC_OK) return 1;
    if (mring_zc_write_reserve(&zc, 1U, false, &lease) != MRING_ZC_OK) return 1;
    const std::uint32_t zc_value = 17U;
    std::memcpy(lease.spans[0].data, &zc_value, sizeof(zc_value));
    if (mring_zc_write_commit(&zc, &lease, 1U) != MRING_ZC_OK) return 1;
    if (mring_zc_read_reserve(&zc, 1U, false, &lease) != MRING_ZC_OK) return 1;
    std::uint32_t zc_out = 0U;
    std::memcpy(&zc_out, lease.spans[0].data, sizeof(zc_out));
    const bool valid = zc_out == 17U;
    return valid && mring_zc_read_release(&zc, &lease, 1U) == MRING_ZC_OK ? 0 : 1;
}
