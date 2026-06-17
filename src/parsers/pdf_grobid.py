# -*- coding: utf-8 -*-



import requests

GROBID_URL = "http://192.168.31.211:8070/api/processFulltextDocument"
PDF_PATH = r"G:\lujing\src\pdf_file\甲状腺癌.pdf"

with open(PDF_PATH, "rb") as f:
    resp = requests.post(
        GROBID_URL,
        files={"input": f},
        data={
            "consolidateHeader": "1",
            "consolidateCitations": "1",
            "teiCoordinates": "true"
        },
        timeout=600
    )

resp.raise_for_status()

xml_text = resp.text

with open("result.xml", "w", encoding="utf-8") as f:
    f.write(xml_text)

print("XML 解析完成")
