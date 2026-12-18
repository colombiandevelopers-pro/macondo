/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Legacy 3DO ARM60 ARMv3 AIF PoC payload (no game source). */
volatile unsigned int maco_3do_poc_magic = 0x33444F31u; /* "3DO1" */

int maco_3do_main(void) {
    maco_3do_poc_magic = 0x4D41434Fu; /* "MACO" */
    return 0;
}
