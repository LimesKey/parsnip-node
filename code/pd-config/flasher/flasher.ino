// One-time TPS25751 (U5) config loader + U21 EEPROM writer for parsnip-node.
// See ../README.md "Flashing". JP6 must be on A (WC low = U21 writable).
//
// pd_image.h is generated, not committed (TI licence):
//   xxd -i -n low_region  ../image/parsnip_TPS25751_F8091166_lowRegion.bin >  pd_image.h
//   xxd -i -n full_flash  ../image/parsnip_TPS25751_F8091166_fullFlash.bin >> pd_image.h
//
// Flow (TRM SLVUCR8B): MODE=='PTCH' -> PBMs, burst lowRegion to the patch
// address, PBMc (p76-79, Fig 5-1 p88) -> MODE=='APP ' -> FLad 0, FLwd the
// fullFlash image in 32-byte chunks, FLvy, FLrd read-back compare (p81-82)
// -> I2Cr the BQ25798 registers TI's driver should have written.
// Serial monitor at 115200; send 'y' to start writing U21.

#include <Wire.h>
#include "pd_image.h"

#define SDA_PIN 8         // I2C_HOST_SDA = U1 IO8
#define SCL_PIN 9         // I2C_HOST_SCL = U1 IO9
#define PD_ADDR 0x20      // U5 I2Ct, ADCIN1=7 / ADCIN2=0 -> index #1 (ds Table 8-5/8-6)
#define PATCH_ADDR 0x30   // any free 7-bit address except 0x00 and 0x20 (TRM p76)
#define BQ_ADDR 0x6B

static bool regWrite(uint8_t reg, const uint8_t *d, uint8_t n) {
  Wire.beginTransmission(PD_ADDR);
  Wire.write(reg);
  Wire.write(n);                      // byte count first (ds Fig 8-30)
  Wire.write(d, n);
  return Wire.endTransmission() == 0;
}

static int regRead(uint8_t reg, uint8_t *d, uint8_t n) {
  Wire.beginTransmission(PD_ADDR);
  Wire.write(reg);
  if (Wire.endTransmission(false)) return -1;
  if (Wire.requestFrom(PD_ADDR, (int)n + 1) != n + 1) return -1;
  uint8_t cnt = Wire.read();          // byte count first (ds Fig 8-31)
  for (int i = 0; i < n; i++) d[i] = Wire.read();
  return cnt;
}

// Run a 4CC task: DATA1 (0x09) <- in, CMD1 (0x08) <- cmd, poll CMD1 to 0.
// Returns false on '!CMD' (rejected) or timeout; DATA1 output lands in out.
static bool task(const char *cmd, const uint8_t *in, uint8_t inLen,
                 uint8_t *out = nullptr, uint8_t outLen = 0, uint32_t timeoutMs = 3000) {
  if (inLen && !regWrite(0x09, in, inLen)) return false;
  if (!regWrite(0x08, (const uint8_t *)cmd, 4)) return false;
  uint8_t c[4];
  for (uint32_t t0 = millis(); millis() - t0 < timeoutMs; delay(2)) {
    if (regRead(0x08, c, 4) < 0) continue;  // U5 may NAK while busy
    if (!memcmp(c, "!CMD", 4)) return false;
    if (!c[0] && !c[1] && !c[2] && !c[3]) {
      if (outLen) regRead(0x09, out, outLen);
      return true;
    }
  }
  return false;
}

static void mode(char m[5]) { m[4] = 0; if (regRead(0x03, (uint8_t *)m, 4) < 0) strcpy(m, "????"); }

static void die(const char *why) { Serial.printf("FAIL: %s\n", why); for (;;) delay(1000); }

static void loadPatch() {
  uint8_t ev[11];
  for (int i = 0; i < 100; i++, delay(10))        // INT_EVENT1.ReadyForPatch = bit 81 (TRM 3.2.6)
    if (regRead(0x14, ev, 11) >= 0 && (ev[10] & 0x02)) break;
  uint32_t n = low_region_len;
  uint8_t in[6] = {uint8_t(n), uint8_t(n >> 8), uint8_t(n >> 16), uint8_t(n >> 24),
                   PATCH_ADDR, 0x32};             // 5 s burst timeout (TRM p76)
  uint8_t st;
  if (!task("PBMs", in, 6, &st, 1) || st) die("PBMs rejected (status in DATA1)");
  for (uint32_t off = 0; off < n; off += 64) {    // pointer auto-increments (Fig 5-2)
    uint32_t k = min<uint32_t>(64, n - off);
    Wire.beginTransmission(PATCH_ADDR);
    Wire.write(low_region + off, k);
    if (Wire.endTransmission()) die("patch burst NAK");
  }
  delayMicroseconds(600);                          // >= 500 us before PBMc (Fig 5-1)
  uint8_t r[40] = {0};
  if (!task("PBMc", nullptr, 0, r, 40, 5000)) die("PBMc rejected");
  // r[0] Return code, r[2] DevicePatchCompleteStatus, r[3] AppConfigPatchCompleteStatus (p78)
  Serial.printf("PBMc: return 0x%02X, patch 0x%02X, appconfig 0x%02X\n", r[0], r[2], r[3]);
  if (r[2] || (r[3] & 0x80)) die("patch or app config not accepted");
}

static void flashEeprom() {
  uint8_t addr[4] = {0, 0, 0, 0}, st = 0xFF;
  if (!task("FLad", addr, 4, &st, 1) || st) die("FLad");
  for (uint32_t off = 0; off < full_flash_len; off += 32) {   // 32-byte pages (TRM p82)
    uint8_t k = min<uint32_t>(32, full_flash_len - off);
    if (!task("FLwd", full_flash + off, k, &st, 1, 1000) || st) {
      Serial.printf("FLwd failed at 0x%05X (0x%02X)\n", off, st);
      die("FLwd");
    }
    if (off % 4096 == 0) Serial.printf("  wrote 0x%05X / 0x%05X\n", off, full_flash_len);
  }
  // FLvy takes "the" flash address; the image header (word 0) points at the
  // app region, so try that first, then 0 (TRM p82 does not say which).
  uint32_t region = full_flash[0] | full_flash[1] << 8 | full_flash[2] << 16 | full_flash[3] << 24;
  for (uint32_t a : {region, (uint32_t)0}) {
    uint8_t in[4] = {uint8_t(a), uint8_t(a >> 8), uint8_t(a >> 16), uint8_t(a >> 24)};
    bool ok = task("FLvy", in, 4, &st, 1, 5000);
    Serial.printf("FLvy(0x%X): %s 0x%02X (0 = valid)\n", a, ok ? "done" : "rejected", st);
  }
  // Read-back compare is the real check (FLrd = 16 bytes, p81).
  uint8_t buf[17];
  for (uint32_t off = 0; off < full_flash_len; off += 16) {
    uint8_t in[4] = {uint8_t(off), uint8_t(off >> 8), uint8_t(off >> 16), uint8_t(off >> 24)};
    if (!task("FLrd", in, 4, buf, 17)) die("FLrd");
    // FLrd output: 16 bytes of memory; some FW put a return code first -> accept either
    uint32_t k = min<uint32_t>(16, full_flash_len - off);
    if (memcmp(buf, full_flash + off, k) && memcmp(buf + 1, full_flash + off, k)) {
      Serial.printf("read-back mismatch at 0x%05X\n", off);
      die("verify");
    }
  }
  Serial.println("U21 read-back matches fullFlash image");
}

static void bqDump() {
  // I2Cr: DATA1 = target, register, count (TRM p85); output byte 0 = return code
  const uint8_t regs[][2] = {{0x0F, 6}, {0x06, 2}, {0x01, 2}, {0x03, 2}};
  for (auto &r : regs) {
    uint8_t in[3] = {BQ_ADDR, r[0], r[1]}, out[8] = {0};
    if (!task("I2Cr", in, 3, out, 1 + r[1])) { Serial.printf("I2Cr 0x%02X rejected\n", r[0]); continue; }
    Serial.printf("BQ25798 0x%02X:", r[0]);
    for (int i = 0; i < r[1]; i++) Serial.printf(" %02X", out[1 + i]);
    Serial.println();
  }
  Serial.println("Expect 0x10=00 (watchdog off), 0x11=00 (AUTO_INDET_EN 0), 0x14=9C;"
                 " 0x13 bit5=1 (750 kHz), bit6 = EN_ACDRV1 (host's job). README 'BQ25798'.");
}

void setup() {
  Serial.begin(115200);
  delay(2000);
  Wire.begin(SDA_PIN, SCL_PIN, 100000);   // <= 400 kHz in APP mode (ds 8.3.11)
  char m[5];
  mode(m);
  Serial.printf("U5 MODE = '%s'\n", m);
  if (!strcmp(m, "PTCH")) { loadPatch(); delay(100); mode(m); Serial.printf("U5 MODE = '%s'\n", m); }
  if (strcmp(m, "APP ")) die("U5 not in APP mode");
  bqDump();
  Serial.println("Write U21 now? JP6 must be on A. Send 'y'.");
  while (Serial.read() != 'y') delay(10);
  flashEeprom();
  Serial.println("Done. Power-cycle the board (cells AND USB) and rerun: MODE must read 'APP '"
                 " before any patch is loaded, i.e. it booted from U21.");
}

void loop() {}
