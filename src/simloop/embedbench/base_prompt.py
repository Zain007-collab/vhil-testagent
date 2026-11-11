"""Base-paper prompt construction, copied verbatim from EmbedAgent.

Source: https://github.com/icip-cas/EmbedAgent, commit
877bae655797d01180b562a673a4dfdaaddbadd6, files eval/infer/untils.py
(sha256 281956eab7d7a40566d5502161401faae34737fa682c63d82de5eff9e318ea37) and eval/infer/prompt.py
(sha256 1e4dc2a1142f4a8e7507b31f31b34d484153df8655dc001cb16afc985404394b). Only the definitions
needed for Setting 1 (with connections) are included; text is unchanged so
that the baseline prompt matches the paper. Xu et al., ICSE 2026,
https://doi.org/10.1145/3744916.3787788.
"""
# fmt: off
# flake8: noqa

platform_description = {
    "Pi-Pico":"""type: pi-pico
pins: 
`GP0` to `GP22`: Digital GPIO pins for input/output operations.
`GP26` to `GP28`: Analog input pins (can also be used as digital GPIO pins).
`GND.1` to `GND.8`: Ground pins
`VSYS`, `VBUS`, `3V3`: Positive power supply""",
    "Arduino Uno Rev3":"""type: arduino-uno
pins: 
`0` to `13`: Digital GPIO pins for input/output operations.
`A0` to `A5`: Analog input pins (can also be used as digital GPIO pins).
`GND.1`, `GND.2`, `GND.3`: Ground pins for connecting to the circuit's ground.
`VIN`: Input voltage pin for external power supply (7-12V recommended).
`5V`: Output pin providing 5V power to connected components.""",
    "Arduino Mega":"""type: arduino-mega
pins:
`0` to `53`: Digital GPIO pins for input/output operations.
`A0` to `A15`: Analog input pins (can also be used as digital GPIO pins).
`GND.1` to `GND.5`: Ground pins for connecting to the circuit's ground.
`VIN`: Input voltage pin for external power supply (7-12V recommended).
`5V`: Output pin providing 5V power to connected components.
Digital pins `2` … `13`, `44`, `45`, and `46` have hardware PWM support (total of 15 PWM channels).
""",
    "ESP32":"""type: esp32-devkit-c-v4
pins:
`0`, `2`, `4`, `5`, `12`, `13`, `14`, `15`, `16`, `17`, `18`, `19`, `21`, `22`, `23`, `25`, `26`, `27`, `32`, `33`, `34`, `35`: GPIO pins
`GND.1` to `GND.3`: Ground pins
`3V3`: Positive power supply"""

}

def get_hardwares(diagram):
    hardwares = []
    for hardware in diagram['parts']:
        hardwares.append({"type": hardware['type'].replace("wokwi-", ""), "id": hardware['id']})
    return hardwares

embed_description = {}

embed_description[0] = {
    "name": "LED",
    "id": 0,
    "description": """type: led
pins: 
`A`: The positive pin of the LED. 
`C`: The negative pin of the LED."""
}

embed_description[1] = {
    "name": "Pushbutton",
    "id": 1,
    "description": """type: pushbutton
pins: 
`1.l` / `1.r`: First contact (left and right pins).
`2.l` / `2.r`: Second contact (left and right pins).
usage:
Connect one pin of the first contact (e.g., `1.r` or `1.l`) to a digital pin configured as INPUT_PULLUP.
Connect one pin of the second contact (e.g., `2.r` or `2.l`) to the ground (GND).
The digital pin will read LOW when the button is pressed and HIGH when the button is not pressed.
Note:
When using the pushbutton, consider adding debouncing to handle the **0.15-second** press duration and avoid false triggers caused by mechanical vibrations.
"""
}

embed_description[2] = {
    "name": "RGB LED",
    "id": 2,
    "description": """type: rgb-led
pins: 
`R`: Controls the brightness of the red LED.
`G`: Controls the brightness of the green LED.
`B`: Controls the brightness of the blue LED.
`COM`: Common pin, connected to the circuit's ground (cathode)"""
}

embed_description[3] = {
    "name": "Seven Segment Display",
    "id": 3,
    "description": """type: 7segment
pins: 
`A`: Top segment
`B`: Top-right segment
`C`: Bottom-right segment
`D`: Bottom segment
`E`: Bottom-left segment
`F`: Top-left segment
`G`: Middle segment
`DP`: Dot LED
`COM.1` / `COM.2`: Common anode pins for connecting to power supply. (anode)"""
}

embed_description[4] = {
    "name": "LED Bar Graph",
    "id": 4,
    "description": """type: led-bar-graph
pins: 
`A1` to `A10`: Anode (positive pin) of LED
`C1` to `C10`: Cathode (negative pin) of LED"""
}

embed_description[5] = {
    "name": "Slide Potentiometer",
    "id": 5,
    "description": """type: slide-potentiometer
pins: 
`GND`: Ground
`SIG`: Output, connect to an analog input pin
`VCC`: Supply voltage
attributes:
value: the value of the potentiometer is between 0 and 1023."""
}

embed_description[6] = {
    "name": "Resistor",
    "id": 6,
    "description": """type: resistor
pins: 
`1`: First pin of the resistor. It connects to one point in the circuit to allow current to flow through the resistor.
`2`: Second pin of the resistor. It connects to another point in the circuit, completing the path for current to flow through the resistor.
Attributes:
value: Specifies the resistance in ohms (Ω). The value is "1000" (1 kΩ)."""
}

embed_description[7] = {
    "name": "74HC595 Shift Register",
    "id": 7,
    "description": """type: 74hc595
pins: 
`DS`: Receives serial data to be shifted into the register.
`SHCP`: Clock signal to shift data into the register on each rising edge.
`STCP`: Latches the shifted data to the output pins on a rising edge.
`OE`: Enables the outputs when low. Connect to GND if not used.
`Q0` to `Q7`: 8-bit parallel output pins for driving external devices.
`MR`: Clears the shift register when low. Connect to VCC if not used.
`GND`: Ground pin for connecting to the circuit's ground.
`VCC`: Supply voltage pin (typically 5V) for powering the chip."""
}

embed_description[8] = {
    "name": "Servo",
    "id": 8,
    "description": """type: servo
pins: 
`PWM`: Servo control signal.
`V+`: Positive voltage (5V).
`GND`: Ground."""
}

def generate_prompt(problem, diagram, hardware_lst, task, platform):
    if type(diagram) == str:
        diagram = eval(diagram)
    connections = diagram['connections']
    connections_str = ""
    for connection in connections:
        connections_str += f"{connection[:2:]}\n"
    example_connections = """["uno:GND.1", "led1:COM"]
["uno:A2", "sr1:SHCP"]
["sr1:MR", "sevseg1:COM.1"]
["rgb1:G", "uno:10"]
...
["r1:1", "bargraph1:C1"]
"""
    hardware_id = get_hardwares(diagram)
    prompt = ""
    prompt += f"""### Problem Description
{problem}
### Components Usage
{hardware_id}
Note:
**id**: the id of the component, which also mentioned in Problem Description
**type**: the type of the component, which also mentioned in Components Infomration
### Components Infomration
{platform_description[platform]}
"""
    for index, num in enumerate(hardware_lst):
        if num != 0:
            prompt += f"""---
{embed_description[index]['description']}
"""
    if task == "with_connection":
        # add connections
        prompt += f"""### Connections
{connections_str}
Note:
Each line in the list represents a single connection between two components, where the elements are formatted as "id:pin ". For example, ["uno:GND.1", "led1:COM"] indicates a connection between the GND.1 pin of the "uno" component and the COM pin of the "led1" component.
"""
        # add task
        prompt += f"""### Task
Your task is to write an Arduino code to solve the problem described above. The code should be able to work with the hardware components listed in the "Components Usage" section, and the connections listed in the "Connections" section.
Note:
1. Your code should include void setup() and void loop() functions.
2. Your code should in code block : ```arduino ```
3. The package you can use is "Servo.h"
"""
    elif task == "without_connection":
        prompt += f"""### Example Connections
Here is an example of connection format:
[CONNECTIONS]
{example_connections}
[/CONNECTIONS]
Note:
Each line in the list represents a single connection between two components, where the elements are formatted as "id:pin ". For example, ["uno:GND.1", "led1:COM"] indicates a connection between the GND.1 pin of the "uno" component and the COM pin of the "led1" component.
**id**: the id can be found in the "Problem Description" and "Components Usage" section.
**pin**: the pins can be found in the "Components Infomration" section.
"""
        prompt += f"""### Task
1. Give connections in the format like "Example Connections" section. The connections should be able to work with the hardware components listed in the "Components Usage" section.
2. write an Arduino code to solve the problem described above. The code should be able to work with the hardware components listed in the "Components Usage" section and the connections you provided.
Note:
1. Your code should include void setup() and void loop() functions.
2. Your connections should in [CONNECTIONS] and [/CONNECTIONS]
3. Your code should in [Arduino Code] and [/Arduino Code]
4. The package you can use is "Servo.h"
"""
    else:
        raise ValueError("task must be 'with_connection', 'without_connection'")
    return prompt
