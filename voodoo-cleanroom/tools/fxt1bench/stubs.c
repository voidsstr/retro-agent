#include <stdlib.h>
float _mesa_ubyte_to_float_color_tab[256];
void *_mesa_malloc(size_t n) { return malloc(n); }
void _mesa_free(void *p) { free(p); }
__attribute__((constructor)) static void init(void) { for (int i = 0; i < 256; i++) _mesa_ubyte_to_float_color_tab[i] = i / 255.0f; }
void _mesa_upscale_teximage2d(void) {}
void *_mesa_make_temp_chan_image(void) { return 0; }
void _mesa_adjust_image_for_convolution(void) {}
int _mesa_image_row_stride(void) { return 0; }
void *_mesa_compressed_image_address(void) { return 0; }
