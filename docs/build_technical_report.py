import json
import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

root=Path.cwd()
out=Path(sys.argv[1])
navy=colors.HexColor("#10213e")
blue=colors.HexColor("#184d8b")
ink=colors.HexColor("#273d57")
pale=colors.HexColor("#eaf2fc")
styles={
    "title":ParagraphStyle("title",fontName="Helvetica-Bold",fontSize=36,leading=42,textColor=navy,spaceAfter=18),
    "chapter":ParagraphStyle("chapter",fontName="Helvetica-Bold",fontSize=25,leading=29,textColor=navy,spaceAfter=18),
    "label":ParagraphStyle("label",fontName="Helvetica-Bold",fontSize=11,leading=15,textColor=blue,spaceBefore=8,spaceAfter=8),
    "body":ParagraphStyle("body",fontName="Helvetica",fontSize=11,leading=17,textColor=ink,spaceAfter=11),
    "small":ParagraphStyle("small",fontName="Helvetica",fontSize=9,leading=12,textColor=ink,spaceAfter=4),
}
def para(t,k="body"):return Paragraph(escape(t),styles[k])
def table(rows,widths):
    t=Table([[para(str(x),"small") for x in row] for row in rows],colWidths=widths,repeatRows=1,hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),pale),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#f5f8fc")]),
                           ("VALIGN",(0,0),(-1,-1),"TOP"),("LINEBELOW",(0,0),(-1,0),.7,blue),
                           ("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)]))
    return t
def graph(lines):
    rows=[[v.strip() for v in re.split(r"\s*→\s*",line)] for line in lines]
    components=[]
    for route in rows:
        stages=[]
        for i,label in enumerate(route):
            if i: stages.append(para("→","label"))
            stages.append(para(label,"small"))
        widths=[22 if i%2 else (470-22*(len(route)-1))/len(route) for i in range(len(stages))]
        card=Table([stages],colWidths=widths,hAlign="LEFT")
        card.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),pale),("VALIGN",(0,0),(-1,-1),"MIDDLE"),
                                  ("BOX",(0,0),(-1,-1),.5,colors.HexColor("#8caac9")),("TOPPADDING",(0,0),(-1,-1),9)]))
        components.extend((card,Spacer(1,8)))
    return components

def footer(canvas,doc):
    canvas.setFillColor(navy)
    canvas.rect(0,A4[1]-12,A4[0],12,fill=1,stroke=0)
    canvas.setStrokeColor(pale);canvas.line(61,44,A4[0]-61,44)
    canvas.setFont("Helvetica",8);canvas.setFillColor(ink)
    canvas.drawString(61,28,"AUTORAX  /  TECHNICAL HANDOVER")
    canvas.drawRightString(A4[0]-61,28,str(doc.page))

src=(root/"docs/AutoraX_Final_Technical_Report.md").read_text(encoding="utf-8-sig")
chapters=[(title.strip(),body.strip()) for title,body in
          re.findall(r"^## ([^\n]+)\n([\s\S]*?)(?=^## |\Z)",src,re.M)]
metrics=json.loads((root/"artifacts/late_delivery_v1/test_eval.json").read_text())["test"]["overall@0.5"]
metadata=json.loads((root/"artifacts/late_delivery_v1/metadata.json").read_text())
workflows=sorted((root/"n8n/trial/workflows").glob("AX-*.json"))
assert len(workflows)==20
evidence=(root/"docs/FINAL_ACCEPTANCE.md").read_text(encoding="utf-8-sig") if (root/"docs/FINAL_ACCEPTANCE.md").exists() else ""
appendices=["Model contract and measured evaluation","Workflow node inventory and routes","Deployment acceptance record"]
story=[Spacer(1,80),para("SUPPLY CHAIN CONTROL TOWER","label"),para("AutoraX","title"),
       para("Final technical report","chapter"),para("Implementation, deployment and acceptance evidence","body"),
       Spacer(1,46),table([["Environment","Address"],["Backend readiness","project-ksmvb.vercel.app/ready"],
                           ["Public fallback","project-574fr.vercel.app"],["Source","github.com/Fara7wa7eed/AutoraX"]],[150,319]),
       Spacer(1,24),para("14 December 2026 · Cairo","label"),PageBreak(),para("Contents","chapter")]
for idx,(name,_) in enumerate(chapters,1):
    story.append(para(f"{idx:02}   {name}","small"))
for name in appendices:
    story.append(para(name,"small"))
for idx,(name,body) in enumerate(chapters,1):
    story.extend([PageBreak(),para(f"SECTION {idx:02}","label"),para(name,"chapter")])
    diagrams=[]
    for line in body.splitlines():
        if line.startswith("Diagram: "):
            diagrams.append(line[9:])
        elif line.startswith("###"):
            story.append(para("Arabic executive summary","label"))
            arabic=out.parent/"arabic-summary.png"
            if arabic.exists():
                img=Image(str(arabic),width=469,height=115)
                img.hAlign=TA_LEFT
                story.append(img)
        elif line.strip() and not any("\u0600"<=ch<="\u06ff" for ch in line):
            story.append(para(line))
    if diagrams:
        story.extend(graph(diagrams))
    if name=="Machine learning":
        story.extend([para("Recorded historical test metrics","label"),
                      table([["Metric","Observed value"],*[(k,metrics[k]) for k in ("n","precision","recall","f1","roc_auc","average_precision")]], [220,249])])
    if name=="Workflow inventory":
        story.append(table([["AX range","Workspace audit"],
                            ["01–15","Operational publishes observed; credentials and provider delivery still require acceptance."],
                            ["16–18","Legacy reference. No active RAG dependency."],
                            ["19–20","Sandbox exports. Unpublished in the workspace inventory."]],[120,349]))
    if name=="Testing and quality assurance" and evidence:
        story.append(para("See the evidence appendix and the editable acceptance matrix for exact live results.","label"))

story.extend([PageBreak(),para("Model contract and measured evaluation","chapter"),
              para(f"Artifact {metadata['model_version']}  /  {metadata['model_type']}  /  {metadata['rows_after_dedupe']} rows after deduplication"),
              table([["Feature","Type"],*[(f,"Numeric" if f in metadata["numeric_features"] else "Categorical") for f in metadata["feature_order"]]],[280,189])])
for start in range(0,len(workflows),2):
    story.extend([PageBreak(),para("Workflow nodes and routes","chapter")])
    for file in workflows[start:start+2]:
        payload=json.loads(file.read_text(encoding="utf-8-sig"))
        story.append(para(payload["name"],"label"))
        table_rows=[["Node","Type / API path"]]
        for n in payload["nodes"]:
            url=n.get("parameters",{}).get("url","")
            route=re.search(r"(/v1/[a-zA-Z0-9_./-]+)",url) if isinstance(url,str) else None
            kind=n["type"].split(".")[-1]
            table_rows.append((n["name"],kind+(" · "+route.group(1) if route else "")))
        story.append(table(table_rows,[230,239]))
story.extend([PageBreak(),para("Deployment acceptance record","chapter")])
for line in evidence.splitlines():
    if line.strip():
        story.append(para(line.lstrip("# ").strip(),"small"))
story.extend([Spacer(1,12),para("References","label"),
              para("Repository: github.com/Fara7wa7eed/AutoraX","small"),
              para("Google Sheets Trigger: docs.n8n.io/integrations/builtin/trigger-nodes/n8n-nodes-base.googlesheetstrigger","small"),
              para("Serverless restrictions: vercel.com/docs/limits","small")])
SimpleDocTemplate(str(out),pagesize=A4,leftMargin=62,rightMargin=62,topMargin=58,bottomMargin=58,
                  title="AutoraX Final Technical Report",author="AutoraX Project").build(story,onFirstPage=footer,onLaterPages=footer)
