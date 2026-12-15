/* Snelle backtest-kern van de tactiekfabriek: niet-overlappende trades (instap volgende candle, H candles vasthouden).
   Telt per tijdvak (seg_end grenzen) n, som en kwadratensom van het rendement (al na kosten/swap, per richting). */
#include <stdint.h>
#include <math.h>
void scan(const uint8_t* sig, const double* fwd, int n, int H, int side, const int* seg_end, int nseg, double* out) {
    for (int k = 0; k < 3 * nseg; k++) out[k] = 0.0;
    int i = 0, s = 0;
    while (i < n - H - 1) {
        if (sig[i] && !isnan(fwd[i])) {      /* zonder koersdata geen trade: dan 1 candle verder (= Python) */
            double v = side > 0 ? fwd[i] : -fwd[i];
            while (s < nseg - 1 && i >= seg_end[s]) s++;
            if (i < seg_end[nseg - 1]) {
                out[3 * s] += 1.0; out[3 * s + 1] += v; out[3 * s + 2] += v * v;
            }
            i += H + 1;
        } else i++;
    }
}
