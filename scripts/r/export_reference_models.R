# Export the legacy R reference quantile tables to neutral, versioned files.
#
# Usage (from the repository root):
#   Rscript scripts/r/export_reference_models.R [legacy_report_dir]
#
# legacy_report_dir defaults to "reference/r_report" (git-ignored legacy material).
# Requires base R and jsonlite only. Writes:
#   src/lipocharts/data/models/<model_id>/quantiles.csv
#   src/lipocharts/data/models/<model_id>/manifest.json
#   src/lipocharts/data/variables.csv
#
# The script re-reads quantiles.csv and stops unless it is identical() to the
# source tables, so the export is lossless. Output is deterministic: running it
# twice on the same inputs and R version gives byte-identical files.

suppressPackageStartupMessages(library(jsonlite))
source(file.path("scripts", "r", "helpers.R"))

legacy_dir <- legacy_dir_from_args()
general_path <- file.path(legacy_dir, general_rel)
ldl_path <- file.path(legacy_dir, ldl_rel)

out_data_dir <- file.path("src", "lipocharts", "data")
out_model_dir <- file.path(out_data_dir, "models", model_id)

# ---- Read sources ------------------------------------------------------------

# Phase 1: the 112 Bruker variables + LDL5_LDL2 (same filter as the legacy report).
phase1 <- read_phase1_tables(legacy_dir)
source_tables <- phase1$tables
lipo_names <- phase1$lipo_names

# ---- Structural checks -------------------------------------------------------

variables <- sort(unique(source_tables$variable), method = "radix")
ages <- sort(unique(source_tables$age))
sexes <- sort(unique(as.character(source_tables$sex)))
stopifnot(
  length(variables) == 113,
  identical(sexes, c("female", "male")),
  identical(ages, 20:90),
  nrow(source_tables) == length(variables) * length(sexes) * length(ages),
  !anyDuplicated(source_tables[key_cols]),
  !anyNA(source_tables)
)
q <- as.matrix(source_tables[value_cols])
p <- as.matrix(source_tables[prob_cols])
stopifnot(all(q[, -1] > q[, -5]), all(p[, -1] > p[, -5]))

# ---- Write quantiles.csv -----------------------------------------------------

export <- data.frame(
  variable = source_tables$variable,
  sex = as.character(source_tables$sex),
  age = as.character(source_tables$age),
  stringsAsFactors = FALSE
)
for (k in 1:5) export[[paste0("p", k)]] <- format_exact(source_tables[[prob_cols[k]]])
for (k in 1:5) export[[paste0("q", k)]] <- format_exact(source_tables[[value_cols[k]]])

dir.create(out_model_dir, recursive = TRUE, showWarnings = FALSE)
quantiles_path <- file.path(out_model_dir, "quantiles.csv")
write_csv_lf(export, quantiles_path)

# ---- Lossless round trip -----------------------------------------------------

back <- read.csv(
  quantiles_path,
  colClasses = c("character", "character", "integer", rep("numeric", 10)),
  stringsAsFactors = FALSE
)
rebuilt <- data.frame(
  variable = back$variable,
  sex = factor(back$sex, levels = levels(source_tables$sex)),
  age = back$age,
  stringsAsFactors = FALSE
)
for (k in 1:5) rebuilt[[prob_cols[k]]] <- back[[paste0("p", k)]]
for (k in 1:5) rebuilt[[value_cols[k]]] <- back[[paste0("q", k)]]
if (!identical(rebuilt, source_tables)) {
  stop("Round trip failed: quantiles.csv is not identical to the source tables.")
}

# ---- Write variables.csv -----------------------------------------------------

# One row per variable in the legacy tables (128). `phase` is "1" for the
# variables whose tables are exported now, "2" for those planned for phase 2,
# and "" while the definition is pending. Origins:
#   bruker       reported by Bruker B.I.LISA (lipo_results.xml)
#   derived_nmr  computed from Bruker NMR values only
#   lab          biochemical (laboratory) assay, not NMR
#   derived_lab  computed from laboratory values
s12 <- "Supplementary Table S12"
bruker_unit <- function(code) {
  ifelse(grepl("PN$", code), "nmol/L", ifelse(code %in% c("ABA1", "LDHD"), "", "mg/dL"))
}
lipo_names <- lipo_names[order(lipo_names$Code, method = "radix"), ]
dictionary_row <- function(code, label, group, unit, origin, formula, status, source, phase) {
  data.frame(
    code = code, label = label, group = group, unit = unit, origin = origin,
    formula = formula, formula_status = status, source = source, phase = phase,
    stringsAsFactors = FALSE
  )
}
ldlc_formula <- paste(
  "TC - HDLC - TG/5 if TG < 400 mg/dL;",
  "otherwise TC/0.948 - HDLC/0.971 - (TG/8.56 + TG * (TC - HDLC)/2140 - TG^2/16100)"
)
a1a2_ratios <- c("HDA1", "H1A1", "H2A1", "H3A1", "H4A1", "TPA1")
a1a2_codes <- paste0(a1a2_ratios, "_", sub("A1$", "A2", a1a2_ratios), "_ratio")
a1a2_formulas <- paste(a1a2_ratios, "/", sub("A1$", "A2", a1a2_ratios))
dictionary <- rbind(
  dictionary_row(
    lipo_names$Code, lipo_names$Variable, as.character(lipo_names$Group),
    bruker_unit(lipo_names$Code), "bruker", "", "",
    paste0("Bruker B.I.LISA lipo_results.xml (PL-5009); ", s12), "1"
  ),
  dictionary_row(
    derived_ratio, "HD/LD-LDL", "Calculated parameters", "", "derived_nmr",
    "L5PN / L2PN", "confirmed",
    "legacy R report script", "1"
  ),
  # Phase 2, from Supplementary Table S12 (codes there: HDL-C, nonHDL-C, LDL-C, rem-C).
  dictionary_row("TC", "Total cholesterol", "Biochemical", "mg/dL", "lab", "", "", s12, "2"),
  dictionary_row("TG", "Total triglycerides", "Biochemical", "mg/dL", "lab", "", "", s12, "2"),
  dictionary_row("HDLC", "HDL cholesterol", "Biochemical", "mg/dL", "lab", "", "", s12, "2"),
  dictionary_row(
    "nonHDLC", "non-HDL cholesterol", "Biochemical", "mg/dL", "lab", "", "", s12, "2"
  ),
  dictionary_row(
    "LDLC", "LDL cholesterol", "Biochemical", "mg/dL", "derived_lab",
    ldlc_formula, "confirmed", s12, "2"
  ),
  dictionary_row(
    "remC", "Remnant cholesterol", "Biochemical", "mg/dL", "derived_lab",
    "TC - HDLC - LDLC", "confirmed", s12, "2"
  ),
  dictionary_row(
    "AIP", "Atherogenic index of plasma (biochemical)", "Ratio", "", "derived_lab",
    "TG / HDLC", "confirmed", s12, "2"
  ),
  dictionary_row(
    "AIP_NMR", "Atherogenic index of plasma (NMR)", "Ratio", "", "derived_nmr",
    "TPTG / HDCH", "confirmed", s12, "2"
  ),
  dictionary_row(
    a1a2_codes, paste(a1a2_formulas, "ratio"), "Ratio", "", "derived_nmr",
    a1a2_formulas, "confirmed", s12, "2"
  ),
  dictionary_row(
    "LDLHDL", "", "", "", "", "", "pending", "not found in reference/ or Table S12", ""
  )
)
dictionary <- dictionary[order(dictionary$code, method = "radix"), ]
stopifnot(
  !anyDuplicated(dictionary$code),
  identical(sort(dictionary$code[dictionary$phase == "1"], method = "radix"), variables),
  setequal(dictionary$code, phase1$legacy_variables)
)
variables_path <- file.path(out_data_dir, "variables.csv")
write_csv_lf(dictionary, variables_path)

# ---- Write manifest.json -----------------------------------------------------

probs_of <- function(df) unname(unlist(df[1, prob_cols]))
manifest <- list(
  schema_version = 1L,
  model_id = model_id,
  description = paste(
    "Age- and sex-specific reference quantiles (QGAM predictions at integer",
    "ages) of NMR lipoprotein parameters, general population, ages 20-90."
  ),
  reference = "Conde R, Gil-Redondo R, et al. eBioMedicine 2025;122:106021.",
  exported_by = "scripts/r/export_reference_models.R",
  exported_with = paste0("R ", getRversion()),
  age_range = c(20L, 90L),
  sexes = sexes,
  n_variables = length(variables),
  n_rows = nrow(export),
  columns = list(
    p1 = prob_cols[1], p2 = prob_cols[2], p3 = prob_cols[3],
    p4 = prob_cols[4], p5 = prob_cols[5],
    q1 = value_cols[1], q2 = value_cols[2], q3 = value_cols[3],
    q4 = value_cols[4], q5 = value_cols[5]
  ),
  sources = list(
    list(
      file = basename(general_rel),
      sha256 = sha256_file(general_path),
      variables = setdiff(variables, derived_ratio),
      probs = probs_of(source_tables[source_tables$variable != derived_ratio, ]),
      provenance = "QGAM models described in the reference publication."
    ),
    list(
      file = basename(ldl_rel),
      sha256 = sha256_file(ldl_path),
      variables = I(derived_ratio),
      probs = probs_of(source_tables[source_tables$variable == derived_ratio, ]),
      provenance = "P10/P90 table; not described in the reference publication."
    )
  ),
  files = list(quantiles.csv = sha256_file(quantiles_path))
)
manifest_path <- file.path(out_model_dir, "manifest.json")
writeLines(
  toJSON(manifest, auto_unbox = TRUE, pretty = TRUE, digits = NA),
  manifest_path,
  useBytes = TRUE
)

cat("Exported", length(variables), "variables,", nrow(export), "rows.\n")
cat("Round trip: identical.\n")
cat("Wrote:", quantiles_path, manifest_path, variables_path, sep = "\n  ")
cat("\n")
