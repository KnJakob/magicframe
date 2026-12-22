#include <RCSwitch.h>

RCSwitch rc;

void setup() {
  Serial.begin(115200);
  rc.enableReceive(0);  // interrupt 0 = D2 on Nano
}

void loop() {
  if (!rc.available()) return;
  Serial.print("value=");
  Serial.print(rc.getReceivedValue());
  Serial.print(" bits=");
  Serial.print(rc.getReceivedBitlength());
  Serial.print(" protocol=");
  Serial.print(rc.getReceivedProtocol());
  Serial.print(" pulse=");
  Serial.println(rc.getReceivedDelay());
  rc.resetAvailable();
}
