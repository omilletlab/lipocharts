# Generate golden test fixtures with the ORIGINAL legacy R code (labutils).
#
# Usage (from the repository root):
#   Rscript scripts/r/make_golden_qps.R [legacy_report_dir] [labutils_dir]
#
# Defaults: legacy_report_dir = "reference/r_report", labutils_dir = "reference/r_lib".
# Requires dplyr and tidyr (used by labutils::compute_model_qps) and jsonlite.
# Reference values come from the legacy .rds tables, not from the exported CSV,
# so the Python tests check the export and the QPS implementation together.
# All inputs are synthetic; no real sample data is used or written.
#
# Writes to tests/fixtures/golden/:
#   qps_grid.csv          compute_qps() over chosen points of every table row
#                         (113 variables x 2 sexes x ages 20, 55, 90)
#   synthetic_input.csv   synthetic wide dataset (ids, sex, age, 113 variables)
#   synthetic_qps.csv     compute_model_qps() on synthetic_input.csv (long format)
#   golden_info.json      provenance: R and package versions, source checksums

suppressPackageStartupMessages({
  library(dplyr)
  library(tidyr)
  library(jsonlite)
})
source(file.path("scripts", "r", "helpers.R"))

args <- commandArgs(trailingOnly = TRUE)
legacy_dir <- legacy_dir_from_args(args)
labutils_dir <- if (length(args) >= 2) args[[2]] else "reference/r_lib"
labutils_qps_file <- file.path(labutils_dir, "R", "qps_functions.R")

# Original legacy functions: compute_qps(), compute_model_qps().
source(labutils_qps_file)

out_dir <- file.path("tests", "fixtures", "golden")
dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)

tables <- read_phase1_tables(legacy_dir)$tables

# ---- 1. compute_qps() grid -----------------------------------------------------

case_labels <- c(
  paste0("q", 1:5),
  "mid12", "mid23", "mid34", "mid45",
  "q1_minus_eps", "q1_plus_eps", "q5_minus_eps", "q5_plus_eps",
  "below", "above", "zero", "minus_one", "missing"
)

grid_points <- function(q) {
  eps1 <- 1e-9 * max(1, abs(q[1]))
  eps5 <- 1e-9 * max(1, abs(q[5]))
  c(
    q,
    (q[-5] + q[-1]) / 2,
    q[1] - eps1, q[1] + eps1, q[5] - eps5, q[5] + eps5,
    q[1] - (q[2] - q[1]), q[5] + (q[5] - q[4]),
    0, -1, NA_real_
  )
}

grid_rows <- tables[tables$age %in% c(20L, 55L, 90L), ]
grid <- do.call(rbind, lapply(seq_len(nrow(grid_rows)), function(i) {
  row <- grid_rows[i, ]
  p <- unname(unlist(row[prob_cols]))
  q <- unname(unlist(row[value_cols]))
  x <- grid_points(q)
  data.frame(
    variable = row$variable,
    sex = as.character(row$sex),
    age = row$age,
    case = case_labels,
    x = x,
    qps = unname(compute_qps(x, p, q)),
    stringsAsFactors = FALSE
  )
}))
grid$x <- format_exact(grid$x)
grid$qps <- format_exact(grid$qps)
write_csv_lf(grid, file.path(out_dir, "qps_grid.csv"))

# ---- 2. compute_model_qps() on a synthetic dataset ---------------------------

set.seed(20251128)
ages <- c(
  15, 19.5, 20, 20.01, 20.5, 25, 26, 26.8, 31.7, 33.3, 40, 45,
  50.99, 58.6, 64, 66, 70.2, 77.4, 84.1, 89, 89.99, 90, 90.5, 100
)
n <- length(ages)
synthetic <- data.frame(
  cic_id = sprintf("S%02d", seq_len(n)),
  sex = rep(c("male", "female"), length.out = n),
  age = ages,
  stringsAsFactors = FALSE
)

variables <- sort(unique(tables$variable), method = "radix")
age_used <- pmin(pmax(trunc(ages), 20L), 90L)
for (v in variables) {
  values <- vapply(seq_len(n), function(i) {
    row <- tables[tables$variable == v &
      tables$sex == synthetic$sex[i] &
      tables$age == age_used[i], ]
    q <- unname(unlist(row[value_cols]))
    if (i == 1) {
      return(q[3]) # exact median: exercises the exact-match branch
    }
    q[1] + runif(1, -0.15, 1.15) * (q[5] - q[1])
  }, numeric(1))
  synthetic[[v]] <- values
}
synthetic[2, "ABA1"] <- NA_real_
# LDL5_LDL2 is derived from its components, as in the legacy report
# (legacy R report script). A missing L2PN gives a missing ratio.
synthetic[3, "L2PN"] <- NA_real_
synthetic$LDL5_LDL2 <- synthetic$L5PN / synthetic$L2PN

# Mixed column-name case, as accepted by the legacy matcher (exact or lower case).
var_cols <- ifelse(seq_along(variables) %% 2 == 0, tolower(variables), variables)
names(synthetic) <- c("cic_id", "sex", "age", var_cols)

result <- compute_model_qps(synthetic, tables, id_vars = "cic_id")
result <- as.data.frame(result)
stopifnot(nrow(result) == n, setequal(names(result), c("cic_id", var_cols)))

long <- do.call(rbind, lapply(var_cols, function(col) {
  data.frame(
    cic_id = result$cic_id,
    column = col,
    qps = result[[col]],
    stringsAsFactors = FALSE
  )
}))
long <- long[order(long$cic_id, long$column, method = "radix"), ]
long$qps <- format_exact(long$qps)
write_csv_lf(long, file.path(out_dir, "synthetic_qps.csv"))

synthetic_out <- synthetic
synthetic_out$age <- format_exact(synthetic_out$age)
for (col in var_cols) synthetic_out[[col]] <- format_exact(synthetic_out[[col]])
write_csv_lf(synthetic_out, file.path(out_dir, "synthetic_input.csv"))

# ---- Provenance ----------------------------------------------------------------

info <- list(
  generated_by = "scripts/r/make_golden_qps.R",
  r_version = as.character(getRversion()),
  packages = list(
    dplyr = as.character(packageVersion("dplyr")),
    tidyr = as.character(packageVersion("tidyr"))
  ),
  legacy_code = list(
    file = "labutils/R/qps_functions.R",
    sha256 = sha256_file(labutils_qps_file)
  ),
  legacy_tables = list(
    list(file = basename(general_rel), sha256 = sha256_file(file.path(legacy_dir, general_rel))),
    list(file = basename(ldl_rel), sha256 = sha256_file(file.path(legacy_dir, ldl_rel)))
  ),
  seed = 20251128L,
  grid_ages = c(20L, 55L, 90L)
)
writeLines(
  toJSON(info, auto_unbox = TRUE, pretty = TRUE),
  file.path(out_dir, "golden_info.json"),
  useBytes = TRUE
)

cat("qps_grid.csv:", nrow(grid), "rows\n")
cat("synthetic_qps.csv:", nrow(long), "rows (", n, "samples )\n")
