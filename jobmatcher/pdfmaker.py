"""Write a simple one-page text PDF with no extra libraries.

Used to make the sample resumes in data/samples/ and test PDFs. It writes a
real PDF (Helvetica text, one line per row), the same kind Word or Google Docs
export, so the Resume Reader reads it exactly as it would a user's resume.
"""


def _escape(text):
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(lines, font_size=10, leading=13):
    """Return the bytes of a one-page PDF showing `lines` top to bottom ([] gives a blank page)."""
    rows = [f"BT /F1 {font_size} Tf {leading} TL 50 790 Td"]
    for line in lines:
        rows.append(f"({_escape(line.encode('latin-1', 'replace').decode('latin-1'))}) Tj T*")
    rows.append("ET")
    stream = "\n".join(rows).encode("latin-1") if lines else b""

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    pdf, offsets = bytearray(b"%PDF-1.4\n"), []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(pdf))
        pdf += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        pdf += f"{offset:010d} 00000 n \n".encode()
    pdf += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(pdf)
