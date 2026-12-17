#include "mring.h"
#include "mring_zc.h"

#include <stdint.h>
#include <string.h>

int main(void)
{
    mring_t ring;
    mring_zc_t zc;
    mring_zc_lease_t lease;
    uint8_t storage[4U * sizeof(uint32_t)];
    uint8_t zc_storage[4U * sizeof(uint32_t)];

    if (mring_init(&ring, storage, sizeof(storage), 4U, sizeof(uint32_t)) != MRING_OK) return 1;
    if (mring_zc_init(&zc, zc_storage, sizeof(zc_storage), 4U, sizeof(uint32_t), 1001U) != MRING_ZC_OK) return 1;
    if (mring_zc_write_reserve(&zc, 1U, false, &lease) != MRING_ZC_OK) return 1;
    { const uint32_t value = 42U; memcpy(lease.spans[0].data, &value, sizeof(value)); }
    if (mring_zc_write_commit(&zc, &lease, 1U) != MRING_ZC_OK) return 1;
    if (mring_zc_read_reserve(&zc, 1U, false, &lease) != MRING_ZC_OK) return 1;
    { uint32_t value = 0U; memcpy(&value, lease.spans[0].data, sizeof(value)); if (value != 42U) return 1; }
    return mring_zc_read_release(&zc, &lease, 1U) == MRING_ZC_OK ? 0 : 1;
}
