# GST Reference Corpus Sources

Official Indian GST reference PDFs stored locally in `rag/corpus/` (git-ignored via `rag/corpus/*.pdf`).

| Document Filename | Title | Publisher | Download URL |
| --- | --- | --- | --- |
| `CGST_Act_2017.pdf` | The Central Goods and Services Tax Act, 2017 (Updated as on 30.09.2020) | Central Board of Indirect Taxes and Customs (CBIC) | https://cbic-gst.gov.in/pdf/CGST-Act-Updated-30092020.pdf |
| `CGST_Rules_2017_Part_A.pdf` | Central Goods and Services Tax (CGST) Rules, 2017 — Part A (Rules, updated as on 01.06.2021) | GST Council Secretariat / CBIC | https://gstcouncil.gov.in/sites/default/files/2024-04/01062021-cgst-rules-2017-part-a-rules.pdf |
| `IGST_Act_2017.pdf` | The Integrated Goods and Services Tax Act, 2017 (Act No. 13 of 2017) | GST Council Secretariat / Ministry of Law and Justice | https://gstcouncil.gov.in/sites/default/files/2024-03/annexure-5-igst-act_2017.pdf |
| `CBIC_GST_An_Update_2019.pdf` | GST — An Update (As on 1st June, 2019) | Central Board of Indirect Taxes and Customs (CBIC) | https://cbic-gst.gov.in/pdf/01062019-GST-An-Update.pdf |

## Coverage Note Against `gst_eval_questions.json`

- **Covered directly by the 4 official PDFs above:** All CGST Act 2017 sections, CGST Rules 2017 rules, IGST Act 2017 sections, and GST basics/overview (28+ of the 40 answerable questions in `data_gen/output/gst_eval_questions.json`).
- **Not available via automated direct PDF download:** Standalone CBIC Notifications (`78/2020-CT`, `10/2023-CT`), Circular `183/15/2022-GST`, CBIC Goods Rate Schedule PDF, GSTN GSTR-2B FAQ / GSTIN Spec / State Code PDFs, and ICAI GST Audit Checklist PDF (legacy CBIC direct PDF URLs returned HTTP 404/500). Any resulting misses are reported honestly in `eval/results/rag_eval.json`.
