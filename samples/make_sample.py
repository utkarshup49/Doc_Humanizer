"""
Builds a small test report (samples/sample_report.docx) with the things a real
report has: headings, long paragraphs, an image, a caption, a table, a
paragraph with a link, an image inside a text paragraph, and references.

Run:  python samples/make_sample.py
"""

import os

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))

LONG_TEXT = (
    "Furthermore, the proposed system leverages a robust convolutional neural network "
    "to classify plant leaf diseases with high accuracy. The model was trained on 54,305 "
    "images across 38 classes and achieved an accuracy of 97.4 percent on the test set [3]. "
    "Moreover, data augmentation techniques such as rotation, flipping and scaling were "
    "utilized to improve generalisation and reduce overfitting during training."
)


def make_diagram(path):
    img = Image.new("RGB", (600, 300), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle([40, 100, 200, 200], outline="black", width=3)
    draw.text((70, 140), "Input Layer", fill="black")
    draw.rectangle([380, 100, 560, 200], outline="black", width=3)
    draw.text((420, 140), "Output Layer", fill="black")
    draw.line([200, 150, 380, 150], fill="red", width=4)
    img.save(path)


def add_hyperlink(paragraph, url, text):
    part = paragraph.part
    r_id = part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = text
    run.append(t)
    link.append(run)
    paragraph._p.append(link)


def main():
    image_path = os.path.join(HERE, "diagram.png")
    make_diagram(image_path)

    doc = Document()
    doc.add_heading("Plant Disease Detection Using Deep Learning", level=0)
    doc.add_heading("1. Introduction", level=1)
    doc.add_paragraph(LONG_TEXT)
    doc.add_paragraph(
        "In addition, it is crucial to note that early detection of crop disease plays a "
        "pivotal role in ensuring food security. Farmers in rural regions often lack access "
        "to experts, which makes an automated and comprehensive solution highly valuable for "
        "the agricultural landscape in developing countries such as India."
    )

    doc.add_heading("2. Architecture", level=1)
    doc.add_picture(image_path, width=Inches(4))
    doc.add_paragraph("Figure 1: Overall architecture of the proposed CNN based system.", style="Caption")

    # A paragraph with text AND an image inside it
    mixed = doc.add_paragraph(
        "The diagram on the left illustrates the data flow of the pipeline, where each image "
        "is first resized to 224 by 224 pixels, then normalised, and finally passed through "
        "five convolutional blocks before reaching the dense classification layer of the model. "
    )
    mixed.add_run().add_picture(image_path, width=Inches(1.5))

    table = doc.add_table(rows=2, cols=2)
    table.style = "Table Grid"
    table.cell(0, 0).text = "Model"
    table.cell(0, 1).text = "Accuracy"
    table.cell(1, 0).text = "ResNet-50"
    table.cell(1, 1).text = "97.4%"

    link_para = doc.add_paragraph(
        "The dataset used in this project is publicly available and can be downloaded from "
        "the official repository maintained by the original authors of the PlantVillage "
        "benchmark, which is widely used in agricultural research studies: "
    )
    add_hyperlink(link_para, "https://plantvillage.psu.edu", "plantvillage.psu.edu")

    doc.add_heading("3. Conclusion", level=1)
    doc.add_paragraph(
        "In conclusion, this study demonstrates that deep learning models can seamlessly "
        "identify plant diseases from leaf images. The results underscore the potential of "
        "such systems to foster sustainable agriculture, and future work will delve into "
        "deploying the model on low cost mobile devices for real time use in the field."
    )

    doc.add_heading("References", level=1)
    doc.add_paragraph(
        "[1] S. P. Mohanty, D. P. Hughes, and M. Salathe, Using deep learning for image-based "
        "plant disease detection, Frontiers in Plant Science, vol. 7, 2016, pp. 1419-1429, "
        "which is a widely cited paper in this field of research and study."
    )

    out = os.path.join(HERE, "sample_report.docx")
    doc.save(out)
    print("Saved", out)


if __name__ == "__main__":
    main()
