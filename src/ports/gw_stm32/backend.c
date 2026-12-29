/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native Game & Watch 2020/2021 (STM32H7B0, Cortex-M7) backend. GPL-2.0.
 *
 * Video: the AOT game renders directly into a 320x240 RGB565 framebuffer in
 * AXI SRAM at 0x24000000. LTDC layer 1 scans out that buffer with the 392x255
 * panel timing (active 380x247, 320x240 window at the origin) using the
 * PLL3R pixel clock. Each present requests a vertical-blanking reload (SRCR.VBR)
 * and waits for it to clear, matching the real panel's ~60 Hz cadence.
 *
 * Input: the G&W D-pad, A/B, GAME, TIME, PAUSE/START/SELECT pins are polled
 * from GPIO IDR registers (active low, internal pull-ups). D-pad -> directions,
 * A/B -> FIRE, GAME/START -> ENTER, TIME/PAUSE/SELECT -> ESC.
 *
 * Clocking: the CPU stays on the 64 MHz HSI reset clock; PLL3 (M=4, N=9, R=24)
 * supplies the 6 MHz LTDC pixel clock and the GPIO/LTDC peripheral clock gates
 * are enabled in RCC. No MPU/caches are enabled, so CPU stores are immediately
 * visible to the LTDC and the emulator's direct-pixel capture path.
 */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "../../hal/hal_gfx.h"

#define GW_SCREEN_W 320u
#define GW_SCREEN_H 240u
#define GW_CANVAS_W 320u
#define GW_CANVAS_H 240u

/* STM32H7B0 memory map used by the runtime. */
#define GW_FRAMEBUFFER_ADDR 0x24000000u

/* RCC (0x58024400). */
#define RCC_BASE        0x58024400u
#define RCC_CR          (*(volatile uint32_t *)(uintptr_t)(RCC_BASE + 0x00u))
#define RCC_PLLCKSELR   (*(volatile uint32_t *)(uintptr_t)(RCC_BASE + 0x28u))
#define RCC_PLLCFGR     (*(volatile uint32_t *)(uintptr_t)(RCC_BASE + 0x2Cu))
#define RCC_PLL1DIVR    (*(volatile uint32_t *)(uintptr_t)(RCC_BASE + 0x30u))
#define RCC_PLL2DIVR    (*(volatile uint32_t *)(uintptr_t)(RCC_BASE + 0x38u))
#define RCC_PLL3DIVR    (*(volatile uint32_t *)(uintptr_t)(RCC_BASE + 0x40u))
#define RCC_AHB3ENR     (*(volatile uint32_t *)(uintptr_t)(RCC_BASE + 0xD4u))
#define RCC_AHB4ENR     (*(volatile uint32_t *)(uintptr_t)(RCC_BASE + 0xE0u))
#define RCC_APB3ENR     (*(volatile uint32_t *)(uintptr_t)(RCC_BASE + 0xE4u))
#define RCC_CR_PLL3ON   (1u << 28)
#define RCC_CR_PLL3RDY  (1u << 29)

/* GPIO ports A..D (0x58020000 + 0x400 per port). */
#define GPIOC_BASE      0x58020800u
#define GPIOD_BASE      0x58020C00u
#define GPIO_MODER_OFF  0x00u
#define GPIO_PUPDR_OFF  0x0Cu
#define GPIO_IDR_OFF    0x10u
#define GPIOC_MODER     (*(volatile uint32_t *)(uintptr_t)(GPIOC_BASE + GPIO_MODER_OFF))
#define GPIOC_PUPDR     (*(volatile uint32_t *)(uintptr_t)(GPIOC_BASE + GPIO_PUPDR_OFF))
#define GPIOC_IDR       (*(volatile uint32_t *)(uintptr_t)(GPIOC_BASE + GPIO_IDR_OFF))
#define GPIOD_MODER     (*(volatile uint32_t *)(uintptr_t)(GPIOD_BASE + GPIO_MODER_OFF))
#define GPIOD_PUPDR     (*(volatile uint32_t *)(uintptr_t)(GPIOD_BASE + GPIO_PUPDR_OFF))
#define GPIOD_IDR       (*(volatile uint32_t *)(uintptr_t)(GPIOD_BASE + GPIO_IDR_OFF))

#define GW_DPAD_A_PINS ((1u << 0) | (1u << 5) | (1u << 9) | (1u << 11) | (1u << 14) | (1u << 15))
#define GW_SYS_PINS    ((1u << 1) | (1u << 5) | (1u << 11) | (1u << 12) | (1u << 13))

/* LTDC (0x50001000) registers used by layer 1 RGB565 scanout. */
#define LTDC_BASE       0x50001000u
#define LTDC_SSCR       (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x08u))
#define LTDC_BPCR       (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x0Cu))
#define LTDC_AWCR       (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x10u))
#define LTDC_TWCR       (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x14u))
#define LTDC_GCR        (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x18u))
#define LTDC_SRCR       (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x24u))
#define LTDC_L1CR       (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x84u))
#define LTDC_L1WHPCR    (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x88u))
#define LTDC_L1WVPCR    (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x8Cu))
#define LTDC_L1CKCR     (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x90u))
#define LTDC_L1PFCR     (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x94u))
#define LTDC_L1CACR     (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x98u))
#define LTDC_L1DCCR     (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0x9Cu))
#define LTDC_L1BFCR     (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0xA0u))
#define LTDC_L1CFBAR    (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0xACu))
#define LTDC_L1CFBLR    (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0xB0u))
#define LTDC_L1CFBLNR   (*(volatile uint32_t *)(uintptr_t)(LTDC_BASE + 0xB4u))
#define LTDC_SRCR_IMR   1u
#define LTDC_SRCR_VBR   2u
#define LTDC_PF_RGB565  2u

/* DMA2D (Chrom-ART, 0x52001000) for hardware RGB565 framebuffer clear. */
#define DMA2D_BASE      0x52001000u
#define DMA2D_CR        (*(volatile uint32_t *)(uintptr_t)(DMA2D_BASE + 0x00u))
#define DMA2D_OPFCCR    (*(volatile uint32_t *)(uintptr_t)(DMA2D_BASE + 0x34u))
#define DMA2D_OCOLR     (*(volatile uint32_t *)(uintptr_t)(DMA2D_BASE + 0x38u))
#define DMA2D_OMAR      (*(volatile uint32_t *)(uintptr_t)(DMA2D_BASE + 0x3Cu))
#define DMA2D_OOR       (*(volatile uint32_t *)(uintptr_t)(DMA2D_BASE + 0x40u))
#define DMA2D_NLR       (*(volatile uint32_t *)(uintptr_t)(DMA2D_BASE + 0x44u))

static void gw_dma2d_fill(uint16_t color)
{
    while (DMA2D_CR & 1u) { }          /* wait if previous transfer active */
    DMA2D_CR = 0x00030000u;            /* mode 11: register-to-memory fill */
    DMA2D_OPFCCR = 2u;                 /* RGB565 */
    DMA2D_OCOLR = color;
    DMA2D_OMAR = GW_FRAMEBUFFER_ADDR;
    DMA2D_OOR = 0u;
    DMA2D_NLR = (GW_SCREEN_W << 16) | GW_SCREEN_H;
    DMA2D_CR = 0x00030001u;            /* START */
    while (DMA2D_CR & 1u) { }
}

static uint16_t *const canvas = (uint16_t *)(uintptr_t)GW_FRAMEBUFFER_ADDR;
static uint16_t frame_clock;
static uint8_t held_keys;

static uint32_t pullup_bits(uint32_t pins)
{
    uint32_t bits = 0;
    unsigned pin;
    for (pin = 0; pin < 16u; ++pin)
        if (pins & (1u << pin))
            bits |= 1u << (pin * 2u);
    return bits;
}

static uint32_t mode_bits(uint32_t pins)
{
    uint32_t bits = 0;
    unsigned pin;
    for (pin = 0; pin < 16u; ++pin)
        if (pins & (1u << pin))
            bits |= 3u << (pin * 2u);
    return bits;
}

static void gw_clock_init(void)
{
    uint32_t value;
    /* HSI stays as SYSCLK (64 MHz). Program PLL1..3 references/divisors so
       the clock tree matches the board firmware, then enable PLL3 only for
       the LTDC pixel clock: 64 MHz / 4 * 9 / 24 = 6 MHz. */
    RCC_PLLCKSELR = (16u << 4) | (25u << 12) | (4u << 20); /* HSI source */
    RCC_PLLCFGR = (2u << 2) | (0x7u << 16) |               /* PLL1 */
                  (1u << 6) | (0x7u << 19) |               /* PLL2 */
                  (3u << 10) | (0x7u << 22);               /* PLL3 */
    RCC_PLL1DIVR = (140u - 1u) | ((2u - 1u) << 9) |
                   ((2u - 1u) << 16) | ((2u - 1u) << 24);
    RCC_PLL2DIVR = (192u - 1u) | ((5u - 1u) << 9) |
                   ((2u - 1u) << 16) | ((5u - 1u) << 24);
    RCC_PLL3DIVR = (9u - 1u) | ((2u - 1u) << 9) |
                   ((2u - 1u) << 16) | ((24u - 1u) << 24);
    value = RCC_CR | RCC_CR_PLL3ON;
    RCC_CR = value;
    while ((RCC_CR & RCC_CR_PLL3RDY) == 0u) {
    }
    /* GPIOA..E clocks, DMA2D AHB3 clock (bit 4), and LTDC APB3 clock. */
    RCC_AHB3ENR = RCC_AHB3ENR | (1u << 4u);
    RCC_AHB4ENR = RCC_AHB4ENR | 0x1Fu;
    RCC_APB3ENR = RCC_APB3ENR | (1u << 3u);
}

static void gw_gpio_init(void)
{
    uint32_t d_mode = mode_bits(GW_DPAD_A_PINS);
    uint32_t c_mode = mode_bits(GW_SYS_PINS);
    uint32_t d_pull = pullup_bits(GW_DPAD_A_PINS);
    uint32_t c_pull = pullup_bits(GW_SYS_PINS);
    GPIOD_MODER = (GPIOD_MODER & ~d_mode) | 0u;
    GPIOD_PUPDR = (GPIOD_PUPDR & ~d_mode) | d_pull;
    GPIOC_MODER = (GPIOC_MODER & ~c_mode) | 0u;
    GPIOC_PUPDR = (GPIOC_PUPDR & ~c_mode) | c_pull;
}

static void gw_ltdc_init(void)
{
    /* Clear the buffer via DMA2D before enabling the panel. */
    gw_dma2d_fill(0u);
    /* 392x255 total, active 380x247, sync 9x1, back porch 60x7.
       STM32H7 LTDC registers place horizontal in bits [27:16] and vertical in [10:0]. */
    LTDC_SSCR = ((9u - 1u) << 16) | (1u - 1u);
    LTDC_BPCR = ((60u - 1u) << 16) | (7u - 1u);
    LTDC_AWCR = ((380u - 1u) << 16) | (247u - 1u);
    LTDC_TWCR = ((392u - 1u) << 16) | (255u - 1u);
    LTDC_GCR = 1u; /* LTDCEN */
    /* Layer 1: 320x240 RGB565 window at the active origin. */
    LTDC_L1WHPCR = 60u | ((60u + GW_SCREEN_W - 1u) << 16);
    LTDC_L1WVPCR = 7u | ((7u + GW_SCREEN_H - 1u) << 16);
    LTDC_L1CKCR = 0u;
    LTDC_L1PFCR = LTDC_PF_RGB565;
    LTDC_L1CACR = 255u;
    LTDC_L1DCCR = 0u;
    LTDC_L1BFCR = 0x607u; /* PAxCA default blending */
    LTDC_L1CFBAR = GW_FRAMEBUFFER_ADDR;
    LTDC_L1CFBLR = ((GW_SCREEN_W * 2u) << 16) | ((GW_SCREEN_W * 2u) + 3u);
    LTDC_L1CFBLNR = GW_SCREEN_H;
    LTDC_L1CR = 1u; /* LEN */
    LTDC_SRCR = LTDC_SRCR_IMR;
}

void console_video_init(void)
{
    frame_clock = 0;
    held_keys = 0;
    gw_clock_init();
    gw_gpio_init();
    gw_ltdc_init();
}

void console_video_shutdown(void)
{
}

void console_video_begin(void)
{
    gw_dma2d_fill(0u);
}

ConsoleCanvas console_video_canvas(void)
{
    ConsoleCanvas c;
    c.pixels = canvas;
    c.width = GW_CANVAS_W;
    c.height = GW_CANVAS_H;
    c.stride = GW_CANVAS_W;
    c.format = CONSOLE_RGB565;
    return c;
}

uint16_t *gw_stm32_map_cache(void)
{
    /* 640x240 RGB565 cache right after the 320x240 framebuffer in AXI SRAM. */
    return (uint16_t *)(uintptr_t)(GW_FRAMEBUFFER_ADDR + GW_SCREEN_W * GW_SCREEN_H * 2u);
}

void console_video_present(void)
{
    LTDC_SRCR = LTDC_SRCR_VBR;
    /* The reload request clears in the next vertical blanking event. This
       also paces the game at the panel refresh rate (~60 Hz at 6 MHz PLL3R). */
    while ((LTDC_SRCR & (LTDC_SRCR_IMR | LTDC_SRCR_VBR)) != 0u) {
    }
    frame_clock++;
}

uint16_t console_input_poll_ex(void)
{
    uint32_t d = GPIOD_IDR;
    uint32_t c = GPIOC_IDR;
    uint16_t keys = 0;
    if ((d & (1u << 11)) == 0u) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if ((d & (1u << 15)) == 0u) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if ((d & (1u << 0)) == 0u) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if ((d & (1u << 14)) == 0u) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if ((d & (1u << 9)) == 0u) keys |= (uint16_t)(1u << HAL_KEY_FIRE);   /* A */
    if ((d & (1u << 5)) == 0u) keys |= (uint16_t)(1u << HAL_KEY_FIRE);   /* B */
    if ((c & (1u << 1)) == 0u) keys |= (uint16_t)(1u << HAL_KEY_ENTER);  /* GAME */
    if ((c & (1u << 11)) == 0u) keys |= (uint16_t)(1u << HAL_KEY_ENTER); /* START */
    if ((c & (1u << 5)) == 0u) keys |= (uint16_t)(1u << HAL_KEY_ESC);    /* TIME */
    if ((c & (1u << 12)) == 0u) keys |= (uint16_t)((1u << HAL_KEY_ESC) | (1u << HAL_KEY_SELECT)); /* SELECT */
    if ((c & (1u << 13)) == 0u) keys |= (uint16_t)(1u << HAL_KEY_ESC);   /* PAUSE */
    held_keys = (uint8_t)keys;
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void)
{
    (void)console_input_poll();
}

uint16_t console_clock(void)
{
    return frame_clock;
}

uint16_t console_clock_hz(void)
{
    return 60u;
}
