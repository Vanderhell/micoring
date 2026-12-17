#include "mring.h"

#include <stdint.h>
#include <stdio.h>

#define FOOTPRINT_CAPACITY 64U
#define FOOTPRINT_ELEMENT_SIZE 16U

mring_t footprint_ring;
uint8_t footprint_storage[FOOTPRINT_CAPACITY * FOOTPRINT_ELEMENT_SIZE];
uint8_t footprint_input[FOOTPRINT_ELEMENT_SIZE];
uint8_t footprint_output[FOOTPRINT_ELEMENT_SIZE];
volatile uint8_t footprint_result;
const size_t footprint_control_bytes = sizeof(mring_t);
const size_t footprint_payload_bytes = sizeof(footprint_storage);

#if defined(MRING_FOOTPRINT_ZERO_COPY)
#include "mring_zc.h"
mring_zc_t footprint_zc_ring;
uint8_t footprint_zc_storage[FOOTPRINT_CAPACITY * FOOTPRINT_ELEMENT_SIZE];
mring_zc_lease_t footprint_lease;
const size_t footprint_zc_control_bytes = sizeof(mring_zc_t);
const size_t footprint_zc_payload_bytes = sizeof(footprint_zc_storage);
#endif

int main(void)
{
    mring_err_t status;
    size_t i;

    for (i = 0U; i < sizeof(footprint_input); ++i) {
        footprint_input[i] = (uint8_t)i;
    }
    status = mring_init(&footprint_ring, footprint_storage,
        sizeof(footprint_storage), FOOTPRINT_CAPACITY, FOOTPRINT_ELEMENT_SIZE);
    if (status != MRING_OK) {
        return 1;
    }
    status = mring_push(&footprint_ring, footprint_input);
    if (status != MRING_OK) {
        return 2;
    }
    status = mring_pop(&footprint_ring, footprint_output);
    if (status != MRING_OK) {
        return 3;
    }
    footprint_result = footprint_output[7];
    (void)printf("mring_control=%zu payload=%zu\n",
        sizeof(mring_t), sizeof(footprint_storage));

#if defined(MRING_FOOTPRINT_ZERO_COPY)
    status = mring_zc_init(&footprint_zc_ring, footprint_zc_storage,
        sizeof(footprint_zc_storage), FOOTPRINT_CAPACITY,
        FOOTPRINT_ELEMENT_SIZE, 1U) == MRING_ZC_OK ? MRING_OK : MRING_ERR_INVALID;
    if (status != MRING_OK ||
        mring_zc_write_reserve(&footprint_zc_ring, 1U, true,
            &footprint_lease) != MRING_ZC_OK) {
        return 4;
    }
    footprint_lease.spans[0].data[0] = footprint_input[0];
    (void)printf("zc_control=%zu zc_lease=%zu zc_payload=%zu\n",
        sizeof(mring_zc_t), sizeof(mring_zc_lease_t), sizeof(footprint_zc_storage));
    if (mring_zc_write_commit(&footprint_zc_ring,
            &footprint_lease, 1U) != MRING_ZC_OK) {
        return 5;
    }
#endif
    return footprint_result == 7U ? 0 : 6;
}
