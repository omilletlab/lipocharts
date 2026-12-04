# Shared constants and helpers for the R scripts in scripts/r/.
# Source from the repository root: source(file.path("scripts", "r", "helpers.R"))

# ---- Legacy sources (relative to the legacy report directory) -----------------

model_id <- "general_population_20_90_20250717"
general_rel <- "data/external/lipo_models/all_models_general_population_20_90_20250717.rds"
ldl_rel <- "data/model_LDL.rds"
names_rel <- "data/external/nmr_lipoprotein_names.v4.rds"

# Legacy column names, in the order p1..p5 / q1..q5.
prob_cols <- c(
  "quantile_limit_down", "quantile_down", "quantile",
  "quantile_up", "quantile_limit_up"
)
value_cols <- c(
  "value_limit_down", "value_down", "value",
  "value_up", "value_limit_up"
)
key_cols <- c("variable", "sex", "age")

derived_ratio <- "LDL5_LDL2"

legacy_dir_from_args <- function(args = commandArgs(trailingOnly = TRUE)) {
  if (length(args) >= 1) args[[1]] else "reference/r_report"
}

# ---- Helpers -----------------------------------------------------------------

sha256_file <- function(path) {
  out <- system2("sha256sum", shQuote(path), stdout = TRUE)
  sub(" .*$", "", out)
}

# Decimal representation with 17 significant digits. By IEEE 754, 17 digits
# identify a binary64 double uniquely, so any correctly rounding parser
# (Python, NumPy, C strtod) recovers exactly the same double.
# Do NOT shorten the output by checking with as.numeric(): R's own parser is
# not always correctly rounded, so a shorter string that round-trips in R can
# parse to a neighbouring double elsewhere. NA is written as an empty string.
format_exact <- function(x) {
  stopifnot(is.numeric(x))
  out <- rep("", length(x))
  ok <- !is.na(x)
  stopifnot(all(is.finite(x[ok])))
  out[ok] <- sprintf("%.17g", x[ok])
  out
}

csv_field <- function(x) {
  x <- ifelse(is.na(x), "", as.character(x))
  needs_quotes <- grepl("[,\"\n]", x)
  x[needs_quotes] <- paste0("\"", gsub("\"", "\"\"", x[needs_quotes]), "\"")
  x
}

write_csv_lf <- function(df, path) {
  lines <- c(
    paste(csv_field(names(df)), collapse = ","),
    do.call(paste, c(lapply(df, csv_field), sep = ","))
  )
  con <- file(path, open = "wb")
  on.exit(close(con))
  writeLines(lines, con, sep = "\n", useBytes = TRUE)
}

read_legacy_table <- function(path) {
  x <- as.data.frame(readRDS(path))
  missing <- setdiff(c(key_cols, prob_cols, value_cols), names(x))
  if (length(missing) > 0) {
    stop("Missing columns in ", path, ": ", paste(missing, collapse = ", "))
  }
  x[, c(key_cols, prob_cols, value_cols)]
}

c_order <- function(df) {
  df[order(df$variable, as.character(df$sex), df$age, method = "radix"), ]
}

# Phase-1 reference tables exactly as the legacy report builds them:
# general tables filtered to the 112 Bruker codes + the LDL5_LDL2 table.
read_phase1_tables <- function(legacy_dir) {
  general <- read_legacy_table(file.path(legacy_dir, general_rel))
  ldl <- read_legacy_table(file.path(legacy_dir, ldl_rel))
  lipo_names <- as.data.frame(readRDS(file.path(legacy_dir, names_rel)))
  bruker_codes <- sort(unique(lipo_names$Code), method = "radix")
  stopifnot(length(bruker_codes) == 112)
  missing_codes <- setdiff(bruker_codes, general$variable)
  if (length(missing_codes) > 0) {
    stop("Codes without a reference table: ", paste(missing_codes, collapse = ", "))
  }
  stopifnot(identical(unique(ldl$variable), derived_ratio))
  tables <- c_order(rbind(general[general$variable %in% bruker_codes, ], ldl))
  rownames(tables) <- NULL
  list(
    tables = tables,
    lipo_names = lipo_names,
    legacy_variables = sort(c(unique(general$variable), derived_ratio), method = "radix")
  )
}
