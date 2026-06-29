// ---------------- L298N pin mapping ----------------
// Left motor
static const uint8_t L_EN = 5;    // PWM
static const uint8_t L_IN1 = 22;
static const uint8_t L_IN2 = 23;

// Right motor
static const uint8_t R_EN = 6;    // PWM
static const uint8_t R_IN3 = 24;
static const uint8_t R_IN4 = 25;

// Optional link/status LED
static const uint8_t LED_LINK = 13;

// ---------------- UART ----------------
static const uint32_t UART_BAUD = 115200;

// ---------------- Timing / control ----------------
static const uint16_t CONTROL_HZ = 40;        // 40 Hz control update
static const uint16_t CMD_TIMEOUT_MS = 250;   // hard brake if stale
static const uint8_t MAX_PWM = 180;           // conservative top speed
static const uint8_t RAMP_STEP = 4;           // slow + smooth

// ---------------- State ----------------
static int8_t targetLeft = 0;     // -1,0,+1
static int8_t targetRight = 0;    // -1,0,+1

static int16_t pwmLeft = 0;       // signed pwm
static int16_t pwmRight = 0;

static uint32_t lastCmdMs = 0;
static uint32_t lastTickMs = 0;
static uint32_t lastStateTxMs = 0;

// ---------------- Helpers ----------------
static int8_t char_to_cmd(char c) {
  if (c == '+') return 1;
  if (c == '-') return -1;
  return 0;
}

static char cmd_to_char(int8_t v) {
  if (v > 0) return '+';
  if (v < 0) return '-';
  return '0';
}

static int16_t ramp_toward(int16_t current, int16_t target, uint8_t step) {
  int16_t diff = target - current;
  if (diff > step) return current + step;
  if (diff < -step) return current - step;
  return target;
}

static void motor_drive_left(int16_t signedPwm) {
  int mag = abs(signedPwm);
  if (mag > 255) mag = 255;

  if (signedPwm > 0) {
    digitalWrite(L_IN1, HIGH);
    digitalWrite(L_IN2, LOW);
    analogWrite(L_EN, mag);
  } else if (signedPwm < 0) {
    digitalWrite(L_IN1, LOW);
    digitalWrite(L_IN2, HIGH);
    analogWrite(L_EN, mag);
  } else {
    // hard brake
    digitalWrite(L_IN1, HIGH);
    digitalWrite(L_IN2, HIGH);
    analogWrite(L_EN, 255);
  }
}

static void motor_drive_right(int16_t signedPwm) {
  int mag = abs(signedPwm);
  if (mag > 255) mag = 255;

  if (signedPwm > 0) {
    digitalWrite(R_IN3, HIGH);
    digitalWrite(R_IN4, LOW);
    analogWrite(R_EN, mag);
  } else if (signedPwm < 0) {
    digitalWrite(R_IN3, LOW);
    digitalWrite(R_IN4, HIGH);
    analogWrite(R_EN, mag);
  } else {
    // hard brake
    digitalWrite(R_IN3, HIGH);
    digitalWrite(R_IN4, HIGH);
    analogWrite(R_EN, 255);
  }
}

static void hard_brake_all() {
  pwmLeft = 0;
  pwmRight = 0;
  targetLeft = 0;
  targetRight = 0;

  digitalWrite(L_IN1, HIGH);
  digitalWrite(L_IN2, HIGH);
  analogWrite(L_EN, 255);

  digitalWrite(R_IN3, HIGH);
  digitalWrite(R_IN4, HIGH);
  analogWrite(R_EN, 255);
}

static void send_state() {
  Serial1.print("STATE,");
  Serial1.print(cmd_to_char(targetLeft));
  Serial1.print(",");
  Serial1.print(cmd_to_char(targetRight));
  Serial1.print("\n");
}

static bool read_frame_nonblocking(int8_t& outL, int8_t& outR) {
  // Expected line: C,+,-
  static char buf[16];
  static uint8_t idx = 0;

  while (Serial1.available() > 0) {
    char c = (char)Serial1.read();
    if (c == '\r') continue;

    if (c == '\n') {
      buf[idx] = '\0';
      idx = 0;

      if (buf[0] != 'C' || buf[1] != ',' || buf[3] != ',') return false;

      outL = char_to_cmd(buf[2]);
      outR = char_to_cmd(buf[4]);
      return true;
    }

    if (idx < sizeof(buf) - 1) {
      buf[idx++] = c;
    } else {
      idx = 0;
    }
  }

  return false;
}

void setup() {
  pinMode(L_EN, OUTPUT);
  pinMode(L_IN1, OUTPUT);
  pinMode(L_IN2, OUTPUT);

  pinMode(R_EN, OUTPUT);
  pinMode(R_IN3, OUTPUT);
  pinMode(R_IN4, OUTPUT);

  pinMode(LED_LINK, OUTPUT);
  digitalWrite(LED_LINK, LOW);

  Serial1.begin(UART_BAUD);

  hard_brake_all();
  lastCmdMs = millis();
  lastTickMs = millis();
}

void loop() {
  // Read UART commands
  int8_t l, r;
  if (read_frame_nonblocking(l, r)) {
    targetLeft = l;
    targetRight = r;
    lastCmdMs = millis();
    digitalWrite(LED_LINK, HIGH);
  }

  uint32_t now = millis();

  // Timeout = hard brake
  if ((now - lastCmdMs) > CMD_TIMEOUT_MS) {
    hard_brake_all();
    digitalWrite(LED_LINK, LOW);
  }

  // 40 Hz control update
  const uint32_t tickMs = 1000UL / CONTROL_HZ;
  if ((now - lastTickMs) >= tickMs) {
    lastTickMs += tickMs;

    // Convert discrete intent to pwm targets
    int16_t targetPwmL = (int16_t)targetLeft * MAX_PWM;
    int16_t targetPwmR = (int16_t)targetRight * MAX_PWM;

    // Always ramp through zero naturally
    pwmLeft = ramp_toward(pwmLeft, targetPwmL, RAMP_STEP);
    pwmRight = ramp_toward(pwmRight, targetPwmR, RAMP_STEP);

    // If target is stop, apply hard brake instead of ramping to coast
    if (targetLeft == 0 && targetRight == 0) {
      hard_brake_all();
    } else {
      motor_drive_left(pwmLeft);
      motor_drive_right(pwmRight);
    }
  }

  // Send current commanded state back to ESP32 at 10 Hz
  if ((now - lastStateTxMs) >= 100) {
    lastStateTxMs = now;
    send_state();
  }
}