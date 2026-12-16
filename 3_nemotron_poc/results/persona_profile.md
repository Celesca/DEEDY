# Persona variety: 8 DEEDY personas vs 800 Nemotron personas vs source

Source = shards 0 and 5 of 11 (181,819 rows). Sampling frame = the 142,236 rows aged 18+. 21.8% of rows are under 18, although the dataset card says adults only.

| | DEEDY 8 | sample 800 | source 18+ | source all rows |
|---|---|---|---|---|
| distinct persona texts | 8 | 800 | 142,236 | 181,819 |
| age mean (SD), range | life stage stated for 3/8 | 48.9 (18.3), 18-100 | 48.1 (18.6), 18-105 | 39.6 (23.2), 0-105 |
| unique occupations | 4 stated | 224 | 565 | 565 |
| unique states | 0 (US); place stated for 2/8 | 52 | 52 | 52 |
| entropy, age_group (bits) | - | 2.76 | 2.77 | 2.93 |
| entropy, sex (bits) | - | 1.00 | 1.00 | 1.00 |
| entropy, education_level (bits) | - | 2.57 | 2.57 | 2.62 |
| entropy, marital_status (bits) | - | 1.74 | 1.74 | 1.65 |
| entropy, occupation (bits) | - | 6.18 | 6.50 | 5.40 |
| entropy, state (bits) | - | 5.01 | 5.04 | 5.04 |

DEEDY personas never state sex, marital status or an exact age; education is stated for 1/8. Their variety is in consumer attitude (price, trust, safety, virality), which Nemotron does not encode. Entropy is not computed for them: most attributes are missing, and 8 items cannot exceed 3 bits.

States include DC and Puerto Rico where they occur.

## Distributions

| | sample 800 | source 18+ | source all rows |
|---|---|---|---|
| age_group: 0-17 | 0.0% | 0.0% | 21.8% |
| age_group: 18-24 | 10.6% | 11.6% | 9.1% |
| age_group: 25-34 | 16.6% | 17.6% | 13.8% |
| age_group: 35-44 | 15.1% | 16.7% | 13.1% |
| age_group: 45-54 | 17.1% | 15.6% | 12.2% |
| age_group: 55-64 | 18.9% | 16.6% | 13.0% |
| age_group: 65-74 | 13.4% | 13.0% | 10.2% |
| age_group: 75+ | 8.2% | 8.8% | 6.9% |
| sex: Female | 50.0% | 50.8% | 50.4% |
| sex: Male | 50.0% | 49.2% | 49.6% |
| education_level: less_than_9th | 4.0% | 4.4% | 25.2% |
| education_level: high_school | 27.3% | 27.0% | 21.1% |
| education_level: some_college | 19.4% | 21.2% | 16.6% |
| education_level: bachelors | 22.4% | 20.4% | 15.9% |
| education_level: graduate | 12.1% | 12.2% | 9.6% |
| education_level: associates | 7.9% | 8.5% | 6.7% |
| education_level: 9th_12th_no_diploma | 7.0% | 6.2% | 4.9% |
| marital_status: never_married | 28.7% | 31.6% | 46.5% |
| marital_status: married_present | 51.5% | 48.9% | 38.3% |
| marital_status: divorced | 11.9% | 11.7% | 9.2% |
| marital_status: widowed | 5.2% | 5.9% | 4.6% |
| marital_status: separated | 2.6% | 1.8% | 1.4% |
| occupation: not_in_workforce | 26.4% | 27.8% | 43.5% |
| occupation: no_occupation | 1.8% | 2.2% | 1.7% |

## How closely the 800 match the source (18+)

Age: KS = 0.036, p = 0.26. For categories, total variation distance (TVD) next to 1,000 other random draws of 800:

| | TVD | median random draw | 95th percentile | random draws at least as far |
|---|---|---|---|---|
| age_group | 0.042 | 0.033 | 0.053 | 22.6% |
| sex | 0.008 | 0.012 | 0.035 | 64.3% |
| education_level | 0.030 | 0.031 | 0.051 | 58.6% |
| marital_status | 0.035 | 0.022 | 0.041 | 11.5% |
| occupation | 0.213 | 0.221 | 0.238 | 80.7% |
| state | 0.078 | 0.088 | 0.106 | 85.3% |

Shards: 55 chi-square tests (11 shards x 5 attributes, all 1,000,000 rows): smallest p = 0.010, 0 rejections after Bonferroni, largest TVD = 0.011.

## Wording of the `persona` sentence (share containing the word stem)

| | sample 800 | source 18+ |
|---|---|---|
| meticulous / disciplined / organized | 62.4% | 60.88% |
| curious | 36.9% | 38.35% |
| blends / balances | 73.4% | 74.09% |
| anxious / worried | 29.0% | 29.15% |
| skeptical | 3.6% | 3.83% |
| hostile / cynical / pessimistic / irritable | 0.0% | 0.02% |

Word-stem counts, not a sentiment classifier. Hostile or cynical traits are almost absent, so the texts by themselves supply little negativity.
