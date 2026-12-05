#include <Servo.h>

const int PIN_SERVO = 9;        // Cambialo al pin donde conectaste el servo
const int ANGULO_CERRADO = 40;
const int ANGULO_ABIERTO = 140;

Servo servoBoca;

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  servoBoca.attach(PIN_SERVO);
  servoBoca.write(ANGULO_CERRADO);
}

void loop() {
  // Python manda una linea con el angulo, por ejemplo "87\n"
  if (Serial.available()) {
    String linea = Serial.readStringUntil('\n');
    linea.trim();
    if (linea.length() > 0) {
      int angulo = linea.toInt();
      angulo = constrain(angulo, ANGULO_CERRADO, ANGULO_ABIERTO);
      servoBoca.write(angulo);
    }
  }
}
