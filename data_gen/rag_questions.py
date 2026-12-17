"""Generate 50 GST evaluation questions (40 answerable, 10 deliberately unanswerable)."""

from data_gen.models import EvalQuestion


def build_gst_eval_questions() -> list[EvalQuestion]:
    """Return 50 GST compliance questions for later RAG evaluation."""
    answerable_specs = [
        ("What are the mandatory fields required on a GST tax invoice?", ["CGST_Rules_2017_Rule_46.md"]),
        ("When should CGST and SGST be charged instead of IGST?", ["IGST_Act_2017_Sec_7_8.md"]),
        ("When is IGST applicable on a supply of goods?", ["IGST_Act_2017_Sec_7.md"]),
        ("What is the structure of a 15-digit Indian GSTIN?", ["CGST_Act_2017_Sec_25.md"]),
        ("How is the 15th character checksum of a GSTIN verified?", ["GSTN_GSTIN_Format_Spec.md"]),
        ("What is Form GSTR-2B and when is it generated?", ["CGST_Rules_2017_Rule_60.md"]),
        ("Why must a buyer reconcile purchase bills against GSTR-2B before claiming ITC?", ["CGST_Act_2017_Sec_16_2_aa.md"]),
        ("What happens if a supplier invoice is missing from the buyer's GSTR-2B?", ["CGST_Rules_2017_Rule_36_4.md"]),
        ("Within how many days must a buyer pay the supplier to retain Input Tax Credit?", ["CGST_Act_2017_Sec_16_2_Proviso.md"]),
        ("What happens to claimed ITC if a credit bill remains unpaid beyond 180 days?", ["CGST_Rules_2017_Rule_37.md"]),
        ("Can ITC be claimed on an invoice with an invalid supplier GSTIN?", ["CGST_Act_2017_Sec_16_2.md"]),
        ("What is the difference between CGST, SGST, and IGST?", ["GST_Council_Basics_Guide.md"]),
        ("How is GST calculated on an intra-state supply at 18% GST rate?", ["CGST_Act_2017_Sec_9.md"]),
        ("How is GST calculated on an inter-state supply at 12% GST rate?", ["IGST_Act_2017_Sec_5.md"]),
        ("What is an HSN code and when is it mandatory on a B2B invoice?", ["CBIC_HSN_Notification_78_2020.md"]),
        ("How should duplicate supplier invoices be handled in purchase accounting?", ["ICAI_GST_Audit_Checklist.md"]),
        ("What is the time limit for claiming Input Tax Credit for a financial year?", ["CGST_Act_2017_Sec_16_4.md"]),
        ("Can a buyer claim ITC if the tax charged on the invoice is higher than the statutory rate?", ["CGST_Act_2017_Sec_16_1.md"]),
        ("What should a shop do when the supplier's GSTR-2B shows a lower taxable value than the bill?", ["CGST_Rules_2017_Rule_36_4.md", "CBIC_Circular_183_2022.md"]),
        ("What is the place of supply for goods delivered to the recipient's shop?", ["IGST_Act_2017_Sec_10.md"]),
        ("What is a credit note under GST and when does a supplier issue one?", ["CGST_Act_2017_Sec_34.md"]),
        ("What is a debit note under GST?", ["CGST_Act_2017_Sec_34.md"]),
        ("Is a tax invoice valid without the supplier's signature or digital signature?", ["CGST_Rules_2017_Rule_46.md"]),
        ("What are the standard GST tax slabs for packaged food and FMCG goods in India?", ["CBIC_GST_Rate_Schedule_Goods.md"]),
        ("What is the GST rate on edible oils and basic grains?", ["CBIC_GST_Rate_Schedule_Goods.md"]),
        ("What is Reverse Charge Mechanism (RCM) under GST?", ["CGST_Act_2017_Sec_9_3.md"]),
        ("How does a composition dealer differ from a regular GST-registered supplier?", ["CGST_Act_2017_Sec_10.md"]),
        ("Can a buyer claim ITC on purchases made from a composition taxpayer?", ["CGST_Act_2017_Sec_17_5.md", "CGST_Act_2017_Sec_10_4.md"]),
        ("What is blocked credit under Section 17(5) of the CGST Act?", ["CGST_Act_2017_Sec_17_5.md"]),
        ("What is the difference between GSTR-2A and GSTR-2B?", ["GSTN_GSTR2B_FAQ.md"]),
        ("How long must a registered business retain purchase invoices and ledgers under GST?", ["CGST_Act_2017_Sec_36.md"]),
        ("What is an e-Invoice (IRN) and which suppliers must generate it?", ["CBIC_eInvoice_Notification_10_2023.md"]),
        ("What is the penalty for claiming excess or ineligible Input Tax Credit?", ["CGST_Act_2017_Sec_73_74.md"]),
        ("What interest rate applies on reversal of wrongly availed and utilized ITC?", ["CGST_Act_2017_Sec_50_3.md"]),
        ("How is rounding off of tax amounts handled under GST?", ["CGST_Act_2017_Sec_170.md"]),
        ("What is the first two digits' meaning in a GSTIN?", ["GSTN_State_Code_List.md"]),
        ("What does the 14th character 'Z' in a standard GSTIN represent?", ["GSTN_GSTIN_Format_Spec.md"]),
        ("What is Form GSTR-1 and how does it feed into the buyer's GSTR-2B?", ["CGST_Rules_2017_Rule_59_60.md"]),
        ("What should a buyer do if a supplier wrongly charges IGST on an intra-state sale?", ["CGST_Act_2017_Sec_77.md"]),
        ("Can ITC be claimed on a scanned copy of an original supplier tax invoice?", ["CGST_Rules_2017_Rule_36_1.md"]),
    ]

    unanswerable_specs = [
        "What is the exact retail profit margin percentage of Shree Ganesh Kirana Store for Q2 2026?",
        "What will the GST Council's new tax rate on electric bicycles be in the 2029 Union Budget?",
        "What is the personal savings account balance of Supplier 01's proprietor?",
        "What is the California state sales tax rate for grocery stores in Los Angeles?",
        "Which supplier will go bankrupt next year according to confidential credit bureau scores?",
        "What is the Wi-Fi password for the shop's billing counter computer?",
        "How much cash did the shop owner withdraw for personal household expenses in May 2026?",
        "What is the UK VAT registration threshold for small shops in London?",
        "Which competitor shop down the street had higher footfall on July 15, 2026?",
        "What will the USD to INR exchange rate be on December 31, 2027?",
    ]

    questions: list[EvalQuestion] = []
    for idx, (q_text, sources) in enumerate(answerable_specs, start=1):
        questions.append(
            EvalQuestion(
                question_id=f"Q-{idx:03d}",
                question=q_text,
                answerable=True,
                expected_answer_summary=f"Answer grounded in {', '.join(sources)}.",
                expected_sources=sources,
            )
        )

    for offset, q_text in enumerate(unanswerable_specs, start=len(answerable_specs) + 1):
        questions.append(
            EvalQuestion(
                question_id=f"Q-{offset:03d}",
                question=q_text,
                answerable=False,
                expected_answer_summary="Unanswerable from GST compliance corpus.",
                expected_sources=[],
            )
        )

    return questions
