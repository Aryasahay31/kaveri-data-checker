"""Hard-coded client data from Kaveri Tyres — exactly as received, mistakes included."""

TRANSPORTER_CSV = """transporter_code,name,gstin,pan,phone,email,active
T001,Sri Murugan Roadways,33ABCPM1234F1Z5,ABCPM1234F,9840012345,ops@srimurugan.in,Y
T002,SRI MURUGAN ROADWAYS PVT LTD,33ABCPM1234F1Z5,ABCPM1234F,9840012345,accounts@srimurugan.in,yes
T003,Hosur Freight Carriers,33AAGFH5678K1Z2,AAGFH5678L,98450 6789,dispatch@hfc.co.in,Y
T004,Deccan Logistics,,AACCD4321P,9900011122,deccanlog@yahoo.com,Y
T005,Coastal Container Movers,33AAECC9876Q1Z,AAECC9876Q,9444455566,ccm.chennai@gmail.com,Y
T006,Bharat Transport Co,29AABCB2468M1Z9,AABCB2468M,9886677889,bharat@gmail,Y
T007,Velan Carriers,33AAKFV1357R1Z4,AAKFV1357R,,,N"""

RATE_CARD_CSV = """rate_id,origin,destination,vehicle_type,rate_basis,rate_inr,transporter_code,valid_from,valid_to,detention
R01,Hosur,Chennai Port,20ft Container Trailer,Per Trip,18500,T005,01-04-2026,31-03-2027,1500/day
R02,Hosur,Chennai Port,20 FT container,per trip,17500,T005,2026-04-01,2027-03-31,
R03,Hosur,Bengaluru,32ft MXL,Per Trip,14000,T001,01-04-2026,31-03-2027,1200/day
R04,HOSUR,Bangalore,32 FT Multi Axle,Per Trip,14200,T002,01-04-2026,31-03-2027,1200/day
R05,Hosur,Coimbatore,32ft MXL,Per Tonne,1150,T003,01-04-2026,30-09-2026,as per actual
R06,Hosur,Hyderabad,32ft SXL,Per Trip,0,T006,01-04-2026,31-03-2027,1000/day
R07,Hosur,Kochi,24ft,Per Trip,31000,T004,01-04-2026,31-03-2027,
R08,Hosur,Vijayawada,32ft MXL,Per Trip,29500,T009,01-04-2026,31-03-2027,1200/day"""

SAP_SAMPLE = {
    "VBELN": "80012345",
    "LFART": "ZEXP",
    "WERKS": "1100",
    "WADAT": "20261125",
    "KUNNR": "300987",
    "NAME1": "EuroTyre Distribution BV",
    "ORT01": "Rotterdam",
    "LAND1": "NL",
    "PSTLZ": "3011",
    "STCD3": "",
    "ROUTE": "HSR-MAA",
    "BRGEW": "21450.000",
    "GEWEI": "KG",
    "BSTKD": "PO-EU-77812",
    "ITEMS": [
        {"POSNR": "000010", "MATNR": "TT-1020-R20", "LFIMG": "180", "VRKME": "EA"}
    ],
}
