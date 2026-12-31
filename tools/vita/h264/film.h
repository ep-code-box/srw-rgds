#pragma once
#include <stdint.h>
typedef struct Film Film;
Film *film_new(void);
void film_free(Film *f);
void film_forget(Film *f); /* after a jump: nothing from before comes out any more */
int film_feed(Film *f, const void *data, uint32_t bytes, uint64_t time); /* one picture's data; NULL: the film is over. < 0: failed */
int film_again(Film *f, uint8_t *to, uint32_t pitch, uint32_t height, uint32_t size[2]);
int film_take(Film *f, uint8_t *to, uint32_t pitch, uint32_t height, uint64_t *time, uint32_t size[2]);
