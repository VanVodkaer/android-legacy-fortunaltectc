#include <stdint.h>
#include <stdio.h>
static uint32_t gray(uint32_t packed){
    uint32_t color = packed & 0x00ffffff;
    return ((77 * ((color >> 16) & 0xff)) + (150 * ((color >> 8) & 0xff)) +
            (29 * (color & 0xff))) >> 8;
}
static unsigned char get_brightness_mapped(int bl_level)
{
	unsigned char backlightlevel;
	switch(bl_level){
	case 254 ...255 : backlightlevel = 255 ; break;
	case 252 ...253 : backlightlevel = 253 ; break;
	case 249 ...251 : backlightlevel = 251 ; break;
	case 247 ...248 : backlightlevel = 248 ; break;
	case 244 ...246 : backlightlevel = 245 ; break;
	case 242 ...243 : backlightlevel = 242 ; break;
	case 239 ...241 : backlightlevel = 239 ; break;
	case 237 ...238 : backlightlevel = 236 ; break;
	case 234 ...236 : backlightlevel = 233 ; break;
	case 232 ...233 : backlightlevel = 230 ; break;
	case 229 ...231 : backlightlevel = 227 ; break;
	case 227 ...228 : backlightlevel = 224 ; break;
	case 225 ...226 : backlightlevel = 221 ; break;
	case 224 : backlightlevel = 220 ; break;
	case 222 ...223 : backlightlevel = 218 ; break;
	case 219 ...221 : backlightlevel = 215 ; break;
	case 217 ...218 : backlightlevel = 212 ; break;
	case 214 ...216 : backlightlevel = 209 ; break;
	case 212 ...213 : backlightlevel = 206 ; break;
	case 209 ...211 : backlightlevel = 203 ; break;
	case 207 ...208 : backlightlevel = 200 ; break;
	case 204 ...206 : backlightlevel = 197 ; break;
	case 202 ...203 : backlightlevel = 194 ; break;
	case 199 ...201 : backlightlevel = 191 ; break;
	case 197 ...198 : backlightlevel = 188 ; break;
	case 194 ...196 : backlightlevel = 185 ; break;
	case 191 ...193 : backlightlevel = 182 ; break;
	case 189 ...190 : backlightlevel = 179 ; break;
	case 186 ...188 : backlightlevel = 176 ; break;
	case 184 ...185 : backlightlevel = 173 ; break;
	case 181 ...183 : backlightlevel = 170 ; break;
	case 179 ...180 : backlightlevel = 167 ; break;
	case 176 ...178 : backlightlevel = 164 ; break;
	case 174 ...175 : backlightlevel = 161 ; break;
	case 171 ...173 : backlightlevel = 158 ; break;
	case 169 ...170 : backlightlevel = 155 ; break;
	case 166 ...168 : backlightlevel = 152 ; break;
	case 164 ...165 : backlightlevel = 149 ; break;
	case 161 ...163 : backlightlevel = 146 ; break;
	case 159 ...160 : backlightlevel = 143 ; break;
	case 156 ...158 : backlightlevel = 140 ; break;
	case 154 ...155 : backlightlevel = 137 ; break;
	case 151 ...153 : backlightlevel = 134 ; break;
	case 149 ...150 : backlightlevel = 131 ; break;
	case 146 ...148 : backlightlevel = 128 ; break;
	case 144 ...145 : backlightlevel = 125 ; break;
	case 141 ...143 : backlightlevel = 122 ; break;
	case 139 ...140 : backlightlevel = 119 ; break;
	case 136 ...138 : backlightlevel = 116 ; break;
	case 134 ...135 : backlightlevel = 115 ; break;
	case 131 ...133 : backlightlevel = 114 ; break;
	case 128 ...130 : backlightlevel = 113 ; break;
	case 126 ...127 : backlightlevel = 110 ; break;
	case 123 ...125 : backlightlevel = 107 ; break;
	case 121 ...122 : backlightlevel = 104 ; break;
	case 118 ...120 : backlightlevel = 101 ; break;
	case 116 ...117 : backlightlevel = 98 ; break;
	case 113 ...115 : backlightlevel = 95 ; break;
	case 111 ...112 : backlightlevel = 92 ; break;
	case 108 ...110 : backlightlevel = 89 ; break;
	case 106 ...107 : backlightlevel = 87 ; break;
	case 103 ...105 : backlightlevel = 85 ; break;
	case 101 ...102 : backlightlevel = 83 ; break;
	case 98 ...100 : backlightlevel = 81 ; break;
	case 96 ...97 : backlightlevel = 79 ; break;
	case 93 ...95 : backlightlevel = 77 ; break;
	case 91 ...92 : backlightlevel = 75 ; break;
	case 88 ...90 : backlightlevel = 73 ; break;
	case 86 ...87 : backlightlevel = 71 ; break;
	case 84 ...85 : backlightlevel = 69 ; break;
	case 83 : backlightlevel = 68 ; break;
	case 81 ...82 : backlightlevel = 67 ; break;
	case 78 ...80 : backlightlevel = 65 ; break;
	case 76 ...77 : backlightlevel = 63 ; break;
	case 73 ...75 : backlightlevel = 61 ; break;
	case 71 ...72 : backlightlevel = 59 ; break;
	case 68 ...70 : backlightlevel = 57 ; break;
	case 65 ...67 : backlightlevel = 55 ; break;
	case 63 ...64 : backlightlevel = 53 ; break;
	case 60 ...62 : backlightlevel = 51 ; break;
	case 58 ...59 : backlightlevel = 49 ; break;
	case 55 ...57 : backlightlevel = 47 ; break;
	case 53 ...54 : backlightlevel = 45 ; break;
	case 50 ...52 : backlightlevel = 43 ; break;
	case 48 ...49 : backlightlevel = 41 ; break;
	case 45 ...47 : backlightlevel = 39 ; break;
	case 43 ...44 : backlightlevel = 37 ; break;
	case 40 ...42 : backlightlevel = 35 ; break;
	case 38 ...39 : backlightlevel = 33 ; break;
	case 35 ...37 : backlightlevel = 31 ; break;
	case 33 ...34 : backlightlevel = 29 ; break;
	case 30 ...32 : backlightlevel = 27 ; break;
	case 28 ...29 : backlightlevel = 25 ; break;
	case 25 ...27 : backlightlevel = 23 ; break;
	case 23 ...24 : backlightlevel = 21 ; break;
	case 20 ...22 : backlightlevel = 19 ; break;
	case 18 ...19 : backlightlevel = 17 ; break;
	case 15 ...17 : backlightlevel = 15 ; break;
	case 13 ...14 : backlightlevel = 13 ; break;
	case 10 ...12 : backlightlevel = 11 ; break;
	case 8 ...9 : backlightlevel = 9 ; break;
	case 1 ...7 : backlightlevel = 7 ; break;
	case 0: backlightlevel = 0 ; break;
	default:
				backlightlevel = 29;  /* 32 */
				break;
	}
	return backlightlevel;
}
int main(void) {
    for (uint32_t i=0;i<256;++i) {
        uint32_t color=0xff000000u|(i<<16)|(i<<8)|i;
        uint32_t level=gray(color);
        if(level!=i)return 1;
        if(putchar(get_brightness_mapped(level))==EOF)return 2;
    }
    return fflush(stdout)!=0;
}
