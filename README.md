# PriceWiz
PriceWiz

To cody!


 [DATA FETCH] | [CALCULATION] | [GUI]
             <->             <->
         MEMORY SPACE       JSON ↓
         /tmp/omie.data          OS
         /tmp/pvgi.data          (get current WiFi)
         /tmp/erse.data





/tmp/erse.data

V (valley)
NV (non valley)
C (medium)
P (peak)

{
        "CICLO-DIARIO BI": {
                "WINTER": {
                        "WEEKDAY":["V", "NV"]
                        "SATURDAY":
                        "SUNDAY":
                },
                "SUMMER": {
                        "WEEKDAY":
                        "SATURDAY":
                        "SUNDAY":
                }
        }
        "CICLO-DIARIO TRI":
        ...
}        

table = read(/tmp/erse.data)
time = gettime()

        (user thing, read from file)
           /                 _ current time (and thresholds from a file)
           |                /           _ current time 
           |                |          /      | 
table["CICLO-DIARIO BI"]["WINTER"]["WEEKDAY"][40]
                                              \_ apply some logic, to map color
                                                 /
---                                             /
                                               / 
table = read(/tmp/omie.data)                  /
time = gettime()                             /
                                            /
table[40] >--------------------------------/




[JSON]
{
"timestamp":""2026/04/20|10:20""
"current_omie_price":"10.00",
"current_erse_color":"green",
"upcoming_sub_label":"Next peak at 18:45"
"barchart24":[["10:00", "20.79", "green"],[],[],...],
"barchart18":...,
"barchart12":...,
"barchart6":...,
"barchart3":...,
}


OMIE -> [ DATA FETCH ] (JSON FORMAT) ->



[table] -> [DATA FETCH] | [CALCULATION] | [GUI]

1º They share a memory space (data fetch writes, calt. reads)
2º Saves it privately, asks progressvly


- Once 1hr (OMIE)
- Once 1month (ERSE)
- Date time ()



[GUI]
Requests different window sizes each hour,
and then displays the correct plot once selected

