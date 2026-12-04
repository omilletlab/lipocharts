# Methods

Statements are attributed to their source: a publication (author and year;
see [References](#references)), the legacy R code that this package ports, or
this package itself.

## Reference population and tables

The reference study analysed 31,275 serum or plasma samples of individuals aged
20-90 years (42.9% women), from cohorts in Portugal, Spain, Austria, Italy and
Western Australia. It quantified 112 lipoprotein parameters with the Bruker
B.I.LISA NMR platform (Conde et al., 2025). For each lipoprotein parameter, it
fitted a Quantile Generalised Additive Model (QGAM) with a thin plate spline
for age, sex-specific smooths and a main effect for sex. The models estimate
five quantiles (2.5th, 25th, 50th, 75th and 97.5th percentiles) as a function
of age (Conde et al., 2025).

`lipocharts` does not refit or evaluate those models. It ships the legacy R
workflow's tables of their predictions at every integer age from 20 to 90, for
each sex (model `general_population_20_90_20250717`), exported from the original
R objects (see [Reference table export](development/model-export.md)).

Phase 1 covers 113 variables: the 112 parameters of the Bruker B.I.LISA
lipoprotein report and the derived ratio `LDL5_LDL2 = L5PN / L2PN`.

## Variables and their origin

The legacy tables contain 128 variables. The full dictionary, with labels,
units and sources, is `src/lipocharts/data/variables.csv`. Origins:

- `bruker`: reported by Bruker B.I.LISA (`lipo_results.xml`). 112 variables,
  phase 1. Units: `*PN` in nmol/L, `ABA1` and `LDHD` unitless, all others in
  mg/dL, as in the Bruker report and in Supplementary Table S12 of Conde et al.
  (2025).
- `derived_nmr`: computed from Bruker values only.
- `lab`: biochemical (laboratory) assay, not NMR.
- `derived_lab`: computed from laboratory values.

Non-Bruker variables. "Table S12" is Supplementary Table S12 of Conde et al.
(2025); its codes are given in brackets when they differ.

| Code | Origin | Formula | Unit | Source | Phase |
|---|---|---|---|---|---|
| `LDL5_LDL2` | derived_nmr | `L5PN / L2PN` | - | legacy R code | 1 |
| `AIP_NMR` | derived_nmr | `TPTG / HDCH` | - | Table S12 | 2 |
| `HDA1_HDA2_ratio` | derived_nmr | `HDA1 / HDA2` | - | Table S12 | 2 |
| `H1A1_H1A2_ratio` | derived_nmr | `H1A1 / H1A2` | - | Table S12 | 2 |
| `H2A1_H2A2_ratio` | derived_nmr | `H2A1 / H2A2` | - | Table S12 | 2 |
| `H3A1_H3A2_ratio` | derived_nmr | `H3A1 / H3A2` | - | Table S12 | 2 |
| `H4A1_H4A2_ratio` | derived_nmr | `H4A1 / H4A2` | - | Table S12 | 2 |
| `TPA1_TPA2_ratio` | derived_nmr | `TPA1 / TPA2` | - | Table S12 | 2 |
| `TC` | lab | measured | mg/dL | Table S12 | 2 |
| `TG` | lab | measured | mg/dL | Table S12 | 2 |
| `HDLC` (HDL-C) | lab | measured | mg/dL | Table S12 | 2 |
| `nonHDLC` (nonHDL-C) | lab | measured | mg/dL | Table S12 | 2 |
| `LDLC` (LDL-C) | derived_lab | see below | mg/dL | Table S12 | 2 |
| `remC` (rem-C) | derived_lab | `TC - HDLC - LDLC` | mg/dL | Table S12 | 2 |
| `AIP` | derived_lab | `TG / HDLC` | - | Table S12 | 2 |
| `LDLHDL` | pending | pending | pending | not found | - |

`LDLC`, with all values in mg/dL:

```text
if TG < 400:  LDLC = TC - HDLC - TG/5
otherwise:    LDLC = TC/0.948 - HDLC/0.971 - (TG/8.56 + TG*(TC - HDLC)/2140 - TG^2/16100)
```

`AIP` and `AIP_NMR` are direct ratios of mg/dL values, not log10 (Table S12
gives the ratio without a logarithm). The reference tables confirm it: their
values are always positive (P2.5 between 0.40 and 0.82, P97.5 up to 8.87),
whereas a log10 scale would give negative lower percentiles and an implausible
upper range; and their medians match the ratio of the component medians on a
direct mg/dL scale (e.g. men aged 45: AIP 1.66 vs TG/HDLC 1.67; AIP_NMR 1.53
vs TPTG/HDCH 1.53), not on a mmol/L scale (0.73).

`LDLHDL` is in the legacy tables but not in Table S12 or any legacy code; its
definition is pending.

## Quantile position score (QPS)

The reference study converted each lipoprotein value to its quantile position
within the expected distribution for the person's age and sex. Values between
the five quantiles were placed by linear interpolation, and values below P2.5
or above P97.5 were given 0 or 1 (Conde et al., 2025). The rule below is the one
implemented by the legacy R code (`labutils::compute_qps`), which this package
reproduces exactly.

For a variable, a sex and an age, the table gives five probabilities
`p1 < ... < p5` and quantile values `q1 < ... < q5`. A value `x` is scored as
follows:

1. Missing `x` gives a missing score.
2. If `x` equals a quantile value `qk`, the score is `pk` (the mean of the
   probabilities if several quantile values are equal).
3. If `x < q1` the score is 0; if `x > q5` the score is 1.
4. Otherwise, with `qi < x < q(i+1)`, the score is interpolated linearly:

```text
QPS = pi + (x - qi) / (q(i+1) - qi) * (p(i+1) - pi)
```

### Age

As in the legacy R code (`labutils::compute_model_qps`), the table row is selected with the age truncated towards zero (26.8 uses age
26) and limited to the range 20-90 (15 uses age 20; 95 uses age 90). The
outputs record when an age was truncated or limited.

### Sex

Accepted values are `male`, `female`, `M` and `F`, in any letter case. Any
other value, or a missing value, is an error that names the sample and the
value.

## MetSCORE

MetSCORE is a score from 0 to 1, computed from serum NMR metabolite and
lipoprotein measurements, that gives a quantitative molecular representation
of metabolic syndrome (Gil-Redondo et al., 2024). Higher values indicate a
profile more strongly associated with metabolic syndrome. It is a molecular
score, not a clinical diagnosis (`metscore` package documentation).
`lipocharts` computes it with the [`metscore`](https://github.com/omilletlab/metscore)
package, the Python implementation of the published model, from 22 inputs:
15 metabolites and 7 lipoprotein parameters.

The report shows MetSCORE in four bands: Optimal (< 0.25), Moderate (< 0.5),
High (< 0.75) and Very High. These bands are display categories of the legacy
R report, not cut-offs from the publication.

## Calculated parameters and cut-offs

The report shows three calculated parameters, coloured by their QPS:
Apo-B/Apo-A1 (`ABA1`) and LDL-Chol/HDL-Chol (`LDHD`), both reported by Bruker,
and log2(HD/LD-LDL), where HD/LD-LDL = `LDL5_LDL2` = `L5PN / L2PN` (legacy R
code).

As in the legacy report, a literature note gives cut-offs for two ratios, as
information only:

- ApoB/ApoA1 above 0.9 in men and 0.8 in women (Walldius and Jungner, 2004);
- LDL/HDL above 3.0 in men and 2.5 in women (Millán et al., 2009).

The legacy report also listed log2(HD/LD-LDL) > 0 with these cut-offs. It is
not an established clinical cut-off, so it is shown apart, as a descriptive
threshold: above it there are more LDL-5 than LDL-2 particles. A higher
LDL-5/LDL-2 particle ratio has been associated with higher BMI (Minaee et al.,
2026, who report the inverse ratio, LDL2:LDL5, decreasing with BMI). That study
supports the direction of the association, not the threshold.

## Validation

Results are compared with the original R code (`labutils::compute_qps` and
`labutils::compute_model_qps`) on synthetic inputs. They are bit-identical.
See `scripts/r/make_golden_qps.R` and `tests/test_golden.py`.

## Known behaviours

Phase 1 reproduces the legacy results exactly, including the following
behaviours:

- **Jump at the tails.** Just below `q1` the score is 0, but at `q1` it is
  `p1` (0.025 for most variables). Likewise the score jumps from `p5` to 1
  just above `q5`.
- **Age truncation without interpolation.** Ages are truncated to whole years
  and the table of that year is used; there is no interpolation between ages.
- **Negative lower percentiles.** For 37 of the 113 phase-1 variables
  (1,196 of 16,046 table rows), the predicted 2.5th percentile is negative
  (QGAM extrapolation), although concentrations cannot be negative.
- **`LDL5_LDL2` uses P10/P90.** Its table uses the 10th and 90th percentiles
  instead of the 2.5th and 97.5th, so its scores are 0 below P10 and 1 above
  P90. This table is not described in Conde et al. (2025).
- **`log2(HD/LD-LDL) > 0` is not an established cut-off.** The legacy report
  (from `generate_report.v5.R`, April 2025) listed it with the literature
  cut-offs, but neither of the two cited sources (Walldius and Jungner, 2004;
  Millán et al., 2009) nor Conde et al. (2025) defines it. It is shown apart, as
  a descriptive threshold (PDF and app; see
  [Calculated parameters](#calculated-parameters-and-cut-offs)).

## Differences from the legacy R code

- Variable names are matched to the tables through an explicit,
  case-insensitive map. The legacy code matched names by converting them to
  upper case, which failed for mixed-case names such as `nonHDLC`, `remC` or
  `H1A1_H1A2_ratio` (those variables are not part of phase 1).
- An unrecognised or missing sex, or a missing age, raises an error naming the
  sample. The legacy code stopped with an uninformative error.
- Age and sex are required for every sample. Assumed values (the legacy report
  used male, 26 years for all samples) must be requested explicitly and are
  recorded in the output (`age_assumed`, `sex_assumed`).
- No silent NA: a variable without a reference table, a derived variable with
  a missing component, or a missing input value gives NA plus a
  `LipochartsWarning` naming the variable and the samples.
- `LDL5_LDL2` is always computed from `L5PN` and `L2PN` when both are in the
  input (as in the legacy report). If the input also has `LDL5_LDL2`, it must
  agree with the computed ratio up to floating-point precision (relative
  tolerance 1e-9), otherwise an error lists the samples. Given alone, without
  its components, it is used as given.
- MetSCORE is computed by the `metscore` package, not by the legacy R model.
  Bruker values are read with the same rule as the legacy workflow (`rawConc`
  when present, otherwise `value`); on the four legacy example samples the
  112 lipoprotein values read are identical to the legacy ones.

## References

- Conde R, Gil-Redondo R, Bizkarguenaga M, et al. Age- and sex-specific
  lipoprotein profiles in general and cardiometabolic population cohorts.
  *eBioMedicine*. 2025;122:106021.
  [doi:10.1016/j.ebiom.2025.106021](https://doi.org/10.1016/j.ebiom.2025.106021)
- Gil-Redondo R, Conde R, Bruzzone C, et al. MetSCORE: a molecular metric to
  evaluate the risk of metabolic syndrome based on serum NMR metabolomics.
  *Cardiovasc Diabetol*. 2024;23:272.
  [doi:10.1186/s12933-024-02363-3](https://doi.org/10.1186/s12933-024-02363-3)
- Millán J, et al. Lipoprotein ratios: physiological significance and
  clinical usefulness in cardiovascular prevention. *Vasc Health Risk Manag*.
  2009;5:757-765.
  [doi:10.2147/vhrm.s6269](https://doi.org/10.2147/vhrm.s6269)
- Minaee N, Masuda R, Nitschke P, et al. High resolution lipoprotein
  subfraction profiling identifies obesity associated distributional changes in
  LDL and HDL subfractions and particle ratios. *Int J Obes*.
  2026;50(10):2195-2204.
  [doi:10.1038/s41366-026-02172-6](https://doi.org/10.1038/s41366-026-02172-6)
- Walldius G, Jungner I. Apolipoprotein B and apolipoprotein A-I: risk
  indicators of coronary heart disease and targets for lipid-modifying
  therapy. *J Intern Med*. 2004;255(2):188-205.
  [doi:10.1046/j.1365-2796.2003.01276.x](https://doi.org/10.1046/j.1365-2796.2003.01276.x)
  The legacy report cites this DOI as "J Intern Med. 2003;254(5):430-440",
  which does not match it. The volume and pages here are those of the DOI.
