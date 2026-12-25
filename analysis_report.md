# Zippto Night Owl — Data Analysis Report

## Executive summary
Night delivery is operationally faster but financially weaker than day delivery. It accounts for **16.89%** of delivered orders since launch and has an **85.72%** repeat rate, yet contribution margin is **−₹21.52/night order** compared with **₹97.17/day order**. The free-delivery experiment increased night orders per assigned user by **14.85%**, but night conversion did not significantly improve and the treatment group had materially worse contribution per order.

## Definitions and methodology
- Night: 00:00–03:59 IST; day: all other hours.
- Since launch: 28 September 2026, 00:00 IST onward.
- Analysis population: deduplicated, non-test, delivered orders.
- Legacy POS timestamps ending in `Z` were converted from UTC to IST; app timestamps were already IST.
- Duplicate resolution: one row per `order_id`, preferring the app record when both app and legacy POS rows existed.
- Refund rows were linked to delivered orders using the base order ID (refund IDs end in `-R`). Refunds reduce net GMV and are used for refund-rate calculations.
- Cost-sheet net revenue formula: 22% × (GMV − discount) + delivery fee. Contribution = net revenue − rider cost by hour − ₹7 packaging − allocated night store cost.
- Night store cost: ₹2,300 per night-enabled store per night, for all store-nights since launch. The model generated 896 store-nights and included zero-order store-nights in the total cost calculation.

## Data quality
| Issue | Count | Treatment |
|---|---:|---|
| Raw order rows | 340,249 | Starting population |\n| Deduplicated unique order IDs | 336,547 | One canonical row retained per order_id |\n| Non-test deduplicated rows | 335,647 | Exclude 900 unique test orders |\n| Unknown customer IDs in raw rows | 917 | All 917 are flagged test rows using C_TEST_QA |
| Duplicate order rows removed | 3,702 | Deduplicate by order_id |
| Exact duplicate rows | 1,133 | Included in duplicate count |
| UTC-stamped raw rows | 102,224 | Convert to IST before classifying night/day |
| Non-canonical city rows after dedup | 101,205 | Normalize four cities |
| Unique test orders excluded | 900 | Exclude is_test=true |
| Refund rows after dedup | 10,005 | Link to delivered order |
| Cancelled rows excluded | 8,661 | Exclude from delivered population |
| Clean delivered orders | 316,981 | Final all-week population |

## Answers to the 12 business questions
| # | Answer |
|---|---|
| 1 | 316,981 delivered orders after cleaning, all 16 weeks. |
| 2 | Net GMV: Bengaluru ₹32,123,772, Mumbai ₹29,164,027, Gurugram ₹17,017,373, Hyderabad ₹16,815,853. |
| 3 | 16.89% night orders (29,343 of 173,726). |
| 4 | Night AOV ₹475.08; day AOV ₹575.30. |
| 5 | Night on-time 80.31%; day on-time 66.58%. |
| 6 | Night contribution −₹21.52/order; day ₹97.17/order. |
| 7 | Hyderabad has the most negative night contribution margin: −₹52.14/order. |
| 8 | 85.72% (7,687 of 8,968) of night customers placed 2+ night orders. |
| 9 | Night refund rate 2.72%; day refund rate 1.81%. |
| 10 | 3,702 duplicate order rows removed. |
| 11 | 102,224 raw rows have UTC-stamped timestamps. |
| 12 | Free delivery 0.7467 night orders/assigned user; control 0.6501; lift 14.85%. |

## Unit economics by city
| City | Night orders | Contribution margin / night order |
|---|---:|---:|
| Bengaluru | 10,070 | ₹-1.77 |
| Mumbai | 8,973 | ₹-9.41 |
| Gurugram | 5,239 | ₹-50.65 |
| Hyderabad | 5,061 | ₹-52.14 |

Night store cost total is ₹2,060,800 (16 night-enabled stores × 56 nights × ₹2,300). The minimum and maximum delivered night orders per store-night were 10 and 66; zero-order store-nights: 0.

## Experiment readout
| Metric | Free delivery | Control |
|---|---:|---:|
| Assigned users | 21,098 | 20,902 |
| Night orders | 15,754 | 13,589 |
| Night orders / assigned user | 0.7467 | 0.6501 |
| Night conversion | 21.53% | 21.18% |
| Night AOV (order-weighted) | ₹475.54 | ₹474.54 |
| Contribution margin / night order | ₹-32.91 | ₹-8.31 |

- Orders per assigned user difference: 0.0966; 95% CI [0.0670, 0.1262], p=1.66e-10.
- Night conversion difference: 0.35 percentage points; 95% CI [-0.43, 1.14], p=0.377.
- Customer-level AOV difference among night buyers: ₹-0.45; 95% CI [₹-6.45, ₹5.56], p=0.884.
- Contribution per assigned user difference: ₹-19.17; 95% CI [₹-20.50, ₹-17.84], p=4.88e-174.
- Randomization checks: pre-launch delivered orders/user p=0.826; city mix chi-square p=0.492. Signup-date standardized difference is small (0.026).

### Weekly novelty pattern
| Week starting | Free delivery orders/user | Control orders/user | Lift |
|---|---:|---:|---:|
| 2026-09-28 | 0.1084 | 0.0794 | 36.6% |
| 2026-10-05 | 0.1003 | 0.0789 | 27.2% |
| 2026-10-12 | 0.0954 | 0.0851 | 12.0% |
| 2026-10-19 | 0.0904 | 0.0790 | 14.4% |
| 2026-10-26 | 0.0883 | 0.0801 | 10.2% |
| 2026-11-02 | 0.0917 | 0.0815 | 12.5% |
| 2026-11-09 | 0.0880 | 0.0819 | 7.5% |
| 2026-11-16 | 0.0842 | 0.0843 | -0.0% |

The treatment lift is strongest in week 1 and converges to approximately zero by week 8. This is consistent with a novelty effect or a short-lived promotion response; the eight-week window is too short to establish long-run habit formation.

## Bonus: do night users order more during the day?
The average number of day orders since launch was 3.44 among customers with a night order and 3.44 among customers without a night order. The difference was not significant (Welch p=0.960). In this sample, night users did not demonstrate additional day-order frequency.

## AI judgment and validation
AI assistance accelerated profiling, code drafting and report structure. I checked the outputs against raw row counts, unique order IDs, source-system timestamp patterns, city aliases, refund linkage, store-night counts and experiment denominators. **One AI error:** an initial duplicate check counted only byte-for-byte identical rows (1,133) and would have understated duplicate orders. The full audit showed 3,702 excess rows by `order_id`, including cross-system copies with different city spellings or timestamp formats; the final pipeline deduplicates on `order_id` and prefers the app row. I also verified that only legacy POS timestamps carry the `Z` suffix; app timestamps are already IST. The supplied cost-sheet formula is followed literally for primary contribution margin; refund-adjusted sensitivity is shown separately.

## Limitations
- Only eight weeks of post-launch behavior are available.
- The experiment's conversion effect is not significant; the frequency effect is concentrated among existing night converters.
- Store-night costs are fixed costs and the allocation method affects per-order city comparisons.
- The primary contribution-margin formula follows the supplied cost sheet. A sensitivity that also reduces goods revenue by refunds yields lower margins (night approximately −₹24.36/order; day approximately ₹94.88/order).
