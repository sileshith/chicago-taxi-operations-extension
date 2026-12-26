# Chicago Taxi capstone inventory — 2026-12-26

Original team: Abdulrahman Kittaneh, Nardos Haile, Spartakus Kaviani, and Sileshi Hirpa (Quad Analytics). This separate folder is for Sileshi's independent extension; the team files remain in place.

## Located material
Original root: /Users/sileshihirpa/Desktop/ASU/2026/3. Fall_2026/B/DAT_490
- datasets/: 300k rows taxi_train_2024.csv, 60k rows taxi_valid_2025_jan_mar.csv, and 60k rows of taxi_test_2025_apr_jun.csv. These are samples, not full trip counts.
- Module_3/RQ2_Analysis_and_Data_Visualizations/: executed notebook, technical DOCX, submitted/RQ2 Spatial and Temporal Analysis.docx, source scripts, figures, result tables, results_summary.json, and a dated community-area boundary snapshot. Its README describes a reproducible sample-based RQ2 workflow.
- 4. EDA/Drafts/: Chicago_Taxi_EDA_Reproducible.ipynb and archived EDA reports and notebooks. 5. Methodology/Submitted/Methodology_Quad Analytics.docx and archived methodology drafts also exist.
- 8. Rough Draft/myDraft/DAT490_Quad_Analytics_Extended_Rough_Draft_v3 (1).pdf contains RQ1 and RQ2 discussion, results, and code listings. It is explicitly a rough draft, not evidence of the final whole-team submission.
- 0 Final version/: RQ2 slide decks and videos including final/finalVersion/RQ2 Analysis .pptx and RQ2 Analysis .mp4; presentation/Sileshi_RQ2_Presentation.pptx is also present.

## Verified state and caveats
The RQ2 README describes sampled pickup activity, fares, spatial and temporal analysis, and exported tables including Moran results. Existing artifacts are evidence of prior work; no analysis was rerun in this inventory.
The rough draft reports RQ1 trip-revenue prediction with a median baseline, linear regression, random forest, and gradient boosting. That is not an area-hour pickup forecast. Standalone RQ1 model files were not located by name in the capstone tree; the reported results have not been independently reproduced here.
The RQ2 README says its 2025 comparison was pending RQ1 selection, while the rough draft reports RQ1 selection and later-trip results. These are different artifacts; their chronology and reconciliation remain unverified.
The EDA build text says pickup-volume forecasting was outside scope without full-volume series and that samples cannot support full counts. A name and text search of the capstone tree found no verified full-data downloader, DuckDB/Parquet pipeline, operational pickup forecast, Airflow DAG, or Streamlit application. This is a scoped finding, not proof that no copy exists elsewhere.

## Reuse and replacement
Reuse the documented definitions, checks, boundary snapshot, notebooks, result tables, and figures as attributed reference material; verify definitions and provenance before comparing full-data results. Replace sample-only counts with a new partitioned full-data ingestion and analysis path. Forecasts, simulation, application, orchestration, and Sol setup remain to be built and tested separately.
Scope: indexed name searches for Chicago, taxi, and Quad across Desktop, Downloads, and Documents, plus inspection and filename/content searches in DAT_490. Indexing and names may miss unindexed or differently named materials. No originals were altered. No download, reproduction, Airflow run, or push has been performed.
