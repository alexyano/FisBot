// Motor A pins
int enA = 3;  // PWM pin
int in1 = 4;
int in2 = 5;

void setup() {
  pinMode(enA, OUTPUT);
  pinMode(in1, OUTPUT);
  pinMode(in2, OUTPUT);
}

void loop() {
  // Forward
  digitalWrite(in1, HIGH);
  digitalWrite(in2, LOW);
  analogWrite(enA, 200);  // speed 0-255
  delay(2000);

  // Stop
  analogWrite(enA, 0);
  delay(1000);

  // Reverse
  digitalWrite(in1, LOW);
  digitalWrite(in2, HIGH);
  analogWrite(enA, 200);
  delay(2000);

  // Stop
  analogWrite(enA, 0);
  delay(1000);
}