// Golden reference: button-debounce LED toggle
// EmbedBench case_002_button_debounce

const int BUTTON_PIN = 2;
const int LED_PIN    = 13;
const unsigned long DEBOUNCE_MS = 50;

bool ledState         = false;
bool lastButtonState  = HIGH;
unsigned long lastChangeTime = 0;

void setup() {
    pinMode(BUTTON_PIN, INPUT_PULLUP);
    pinMode(LED_PIN, OUTPUT);
    digitalWrite(LED_PIN, LOW);
}

void loop() {
    bool reading = digitalRead(BUTTON_PIN);

    if (reading != lastButtonState) {
        lastChangeTime = millis();
    }

    if ((millis() - lastChangeTime) >= DEBOUNCE_MS) {
        if (reading == LOW) {          // button pressed (active-low)
            ledState = !ledState;
            digitalWrite(LED_PIN, ledState ? HIGH : LOW);
            // Wait for release before accepting next press
            while (digitalRead(BUTTON_PIN) == LOW) {}
            lastChangeTime = millis();
        }
    }

    lastButtonState = reading;
}
