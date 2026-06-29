#ifndef ESP32_COM_H
#define ESP32_COM_H

#include <ArduinoJson.h>  
#include "sensors.h"  
#include "timing.h"

bool read_frame_nonblocking(int& outL, int& outR);

void serializeData();
void sendData();
void initEspCom();
void espComm();
extern char jsonData[1024];

const unsigned long UART_BAUD = esp_baud_rate;
#endif