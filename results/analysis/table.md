# Run table

Token counts are per question. `traces` is the mean number of sampled traces.

| run | mode | model | dataset | n | acc | tok/query | tok/trace | traces | reason tok | answer tok | answer-cap | early-stop |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `20260930-183908_greedy_r1-distill-1.5b_math500` | greedy unbudgeted | r1-distill-1.5b | math500 | 20 | 90.0% | 3193 | 3193 | 1.0 | 2862 | 324 | 0% | - |
| `20260930-184648_fixed_r1-distill-1.5b_math500` | fixed B=1024 | r1-distill-1.5b | math500 | 20 | 85.0% | 1206 | 1206 | 1.0 | 1011 | 288 | 5% | - |
| `20260930-184949_fixed_r1-distill-1.5b_math500` | fixed B=4096 | r1-distill-1.5b | math500 | 20 | 90.0% | 2327 | 2327 | 1.0 | 2274 | 297 | 5% | - |
| `20260930-185549_sc_r1-distill-1.5b_math500` | sc B=2048 N=4 | r1-distill-1.5b | math500 | 20 | 85.0% | 7190 | 1798 | 4.0 | 6818 | 1405 | 0% | - |
| `20260930-191532_adaptive_r1-distill-1.5b_math500` | adaptive B=mixed(1024) probe=2048 | r1-distill-1.5b | math500 | 20 | 90.0% | 6218 | 2440 | 2.5 | 4933 | 1264 | 15% | 90% |
| `20260930-194853_greedy_r1-distill-7b_math500` | greedy unbudgeted | r1-distill-7b | math500 | 30 | 83.3% | 3559 | 3559 | 1.0 | 3235 | 307 | 0% | - |
| `20260930-201839_fixed_r1-distill-7b_math500` | fixed B=1024 | r1-distill-7b | math500 | 30 | 83.3% | 1510 | 1510 | 1.0 | 888 | 616 | 17% | - |
| `20260930-201839_fixed_r1-distill-7b_math500` | fixed B=2048 | r1-distill-7b | math500 | 30 | 83.3% | 1903 | 1903 | 1.0 | 1397 | 502 | 17% | - |
| `20260930-201839_fixed_r1-distill-7b_math500` | fixed B=4096 | r1-distill-7b | math500 | 30 | 83.3% | 2372 | 2372 | 1.0 | 1926 | 440 | 10% | - |
| `20260930-210655_sc_r1-distill-7b_math500` | sc B=2048 N=4 | r1-distill-7b | math500 | 30 | 86.7% | 7772 | 1943 | 4.0 | 5814 | 1938 | 7% | - |
| `20260930-221132_adaptive_r1-distill-7b_math500` | adaptive B=mixed(1024) probe=4096 | r1-distill-7b | math500 | 30 | 83.3% | 7312 | 2845 | 2.4 | 5556 | 1742 | 17% | 90% |
| `20260930-234926_adaptive_r1-distill-7b_math500` | adaptive B=mixed(1024) alloc-only probe=1024 | r1-distill-7b | math500 | 30 | 76.7% | 1636 | 1636 | 1.0 | 967 | 666 | 33% | - |
| `20261001-000419_adaptive_r1-distill-7b_math500` | adaptive B=mixed(1024) probe=4096 | r1-distill-7b | math500 | 28 | 92.9% | 6736 | 2847 | 2.2 | 5167 | 1550 | 11% | 93% |
| `20261001-010333_greedy_r1-distill-7b_aime2024` | greedy unbudgeted | r1-distill-7b | aime2024 | 30 | 46.7% | 11164 | 11164 | 1.0 | 10776 | 356 | 0% | - |
| `20261001-042537_fixed_r1-distill-7b_aime2024` | fixed B=1024 | r1-distill-7b | aime2024 | 30 | 40.0% | 9554 | 9554 | 1.0 | 1021 | 8516 | 20% | - |
| `20261001-042537_fixed_r1-distill-7b_aime2024` | fixed B=2048 | r1-distill-7b | aime2024 | 30 | 50.0% | 8752 | 8752 | 1.0 | 2037 | 6686 | 17% | - |
| `20261001-042537_fixed_r1-distill-7b_aime2024` | fixed B=4096 | r1-distill-7b | aime2024 | 30 | 40.0% | 9553 | 9553 | 1.0 | 3911 | 5620 | 3% | - |
| `20261001-083649_greedy_r1-distill-7b_aime2024` | greedy unbudgeted | r1-distill-7b | aime2024 | 30 | 50.0% | 10801 | 10801 | 1.0 | 10415 | 351 | 0% | - |
| `20261001-101629_fixed_r1-distill-7b-q6k_math500` | fixed B=1024 | r1-distill-7b-q6k | math500 | 30 | 83.3% | 1802 | 1802 | 1.0 | 961 | 834 | 0% | - |
| `20261001-101629_fixed_r1-distill-7b-q6k_math500` | fixed B=2048 | r1-distill-7b-q6k | math500 | 30 | 86.7% | 2383 | 2383 | 1.0 | 1484 | 890 | 0% | - |
| `20261001-101629_fixed_r1-distill-7b-q6k_math500` | fixed B=4096 | r1-distill-7b-q6k | math500 | 30 | 90.0% | 2569 | 2569 | 1.0 | 1887 | 674 | 0% | - |
| `20261001-112735_greedy_r1-distill-7b-q6k_math500` | greedy unbudgeted | r1-distill-7b-q6k | math500 | 30 | 90.0% | 2836 | 2836 | 1.0 | 2462 | 363 | 0% | - |
| `20261001-115731_fixed_r1-distill-7b_math500` | fixed B=128 | r1-distill-7b | math500 | 30 | 73.3% | 830 | 830 | 1.0 | 126 | 701 | 43% | - |
| `20261001-115731_fixed_r1-distill-7b_math500` | fixed B=256 | r1-distill-7b | math500 | 30 | 80.0% | 836 | 836 | 1.0 | 247 | 586 | 20% | - |
| `20261001-115731_fixed_r1-distill-7b_math500` | fixed B=384 | r1-distill-7b | math500 | 30 | 83.3% | 941 | 941 | 1.0 | 373 | 564 | 17% | - |
| `20261001-115731_fixed_r1-distill-7b_math500` | fixed B=512 | r1-distill-7b | math500 | 30 | 90.0% | 1069 | 1069 | 1.0 | 466 | 599 | 17% | - |
| `20261001-115731_fixed_r1-distill-7b_math500` | fixed B=768 | r1-distill-7b | math500 | 30 | 76.7% | 1328 | 1328 | 1.0 | 742 | 582 | 23% | - |
| `20261001-124047_fixed_r1-distill-7b-q6k_math500` | fixed B=256 | r1-distill-7b-q6k | math500 | 30 | 76.7% | 872 | 872 | 1.0 | 247 | 622 | 33% | - |
| `20261001-124047_fixed_r1-distill-7b-q6k_math500` | fixed B=512 | r1-distill-7b-q6k | math500 | 22 | 90.9% | 1019 | 1019 | 1.0 | 467 | 548 | 14% | - |
| `20261001-125848_fixed_r1-distill-7b_math500` | fixed B=128 | r1-distill-7b | math500 | 30 | 83.3% | 2020 | 2020 | 1.0 | 127 | 1889 | 3% | - |
| `20261001-125848_fixed_r1-distill-7b_math500` | fixed B=256 | r1-distill-7b | math500 | 30 | 86.7% | 1264 | 1264 | 1.0 | 250 | 1001 | 0% | - |
| `20261001-125848_fixed_r1-distill-7b_math500` | fixed B=384 | r1-distill-7b | math500 | 30 | 86.7% | 1764 | 1764 | 1.0 | 377 | 1381 | 0% | - |
| `20261001-125848_fixed_r1-distill-7b_math500` | fixed B=512 | r1-distill-7b | math500 | 30 | 86.7% | 2229 | 2229 | 1.0 | 497 | 1724 | 0% | - |
| `20261001-125848_fixed_r1-distill-7b_math500` | fixed B=768 | r1-distill-7b | math500 | 30 | 93.3% | 2243 | 2243 | 1.0 | 741 | 1490 | 0% | - |
| `20261001-142034_fixed_r1-distill-7b-q6k_math500` | fixed B=128 | r1-distill-7b-q6k | math500 | 30 | 90.0% | 1745 | 1745 | 1.0 | 127 | 1615 | 3% | - |
| `20261001-142034_fixed_r1-distill-7b-q6k_math500` | fixed B=256 | r1-distill-7b-q6k | math500 | 30 | 90.0% | 1337 | 1337 | 1.0 | 246 | 1087 | 0% | - |
| `20261001-142034_fixed_r1-distill-7b-q6k_math500` | fixed B=384 | r1-distill-7b-q6k | math500 | 30 | 93.3% | 1843 | 1843 | 1.0 | 368 | 1469 | 0% | - |
| `20261001-142034_fixed_r1-distill-7b-q6k_math500` | fixed B=512 | r1-distill-7b-q6k | math500 | 30 | 90.0% | 1689 | 1689 | 1.0 | 464 | 1219 | 0% | - |
| `20261001-152804_fixed_r1-distill-7b_math500` | fixed B=128 | r1-distill-7b | math500 | 120 | 87.5% | 2148 | 2148 | 1.0 | 127 | 2009 | 0% | - |
| `20261001-152804_fixed_r1-distill-7b_math500` | fixed B=256 | r1-distill-7b | math500 | 120 | 85.8% | 1914 | 1914 | 1.0 | 251 | 1657 | 2% | - |
| `20261001-152804_fixed_r1-distill-7b_math500` | fixed B=512 | r1-distill-7b | math500 | 120 | 88.3% | 2286 | 2286 | 1.0 | 498 | 1779 | 2% | - |
| `20261001-185534_fixed_r1-distill-7b-q6k_math500` | fixed B=128 | r1-distill-7b-q6k | math500 | 120 | 85.8% | 1973 | 1973 | 1.0 | 128 | 1840 | 2% | - |
| `20261001-185534_fixed_r1-distill-7b-q6k_math500` | fixed B=256 | r1-distill-7b-q6k | math500 | 120 | 84.2% | 1814 | 1814 | 1.0 | 252 | 1555 | 2% | - |
| `20261001-185534_fixed_r1-distill-7b-q6k_math500` | fixed B=512 | r1-distill-7b-q6k | math500 | 120 | 87.5% | 2169 | 2169 | 1.0 | 491 | 1672 | 2% | - |
| `20261001-225414_greedy_r1-distill-7b_math500` | greedy unbudgeted | r1-distill-7b | math500 | 120 | 88.3% | 3378 | 3378 | 1.0 | 3039 | 331 | 0% | - |
| `20261002-004445_greedy_r1-distill-7b-q6k_math500` | greedy unbudgeted | r1-distill-7b-q6k | math500 | 120 | 93.3% | 3285 | 3285 | 1.0 | 2941 | 334 | 0% | - |
| `20261002-025728_greedy_r1-distill-7b_aime2024` | greedy unbudgeted | r1-distill-7b | aime2024 | 30 | 43.3% | 13089 | 13089 | 1.0 | 12522 | 538 | 0% | - |
| `20261003-002203_fixed_r1-distill-7b_aime_combined` | fixed B=1024 | r1-distill-7b | aime_combined | 120 | 39.2% | 9528 | 9528 | 1.0 | 1021 | 8488 | 18% | - |
| `20261003-055050_fixed_r1-distill-7b_aime_combined` | fixed B=2048 | r1-distill-7b | aime_combined | 120 | 42.5% | 9117 | 9117 | 1.0 | 2026 | 7060 | 12% | - |
| `20261003-055722_greedy_r1-distill-7b_math500` | greedy unbudgeted | r1-distill-7b | math500 | 30 | 90.0% | 2643 | 2643 | 1.0 | 2296 | 342 | 0% | - |
| `20261003-105847_greedy_r1-distill-7b_aime_combined` | greedy unbudgeted | r1-distill-7b | aime_combined | 120 | 44.2% | 11008 | 11008 | 1.0 | 10567 | 394 | 0% | - |
| `20261003-171342_fixed_qwen3-4b_math500` | fixed B=128 | qwen3-4b | math500 | 120 | 90.0% | 3780 | 3780 | 1.0 | 128 | 3642 | 6% | - |
| `20261003-171342_fixed_qwen3-4b_math500` | fixed B=256 | qwen3-4b | math500 | 120 | 91.7% | 3393 | 3393 | 1.0 | 256 | 3125 | 4% | - |
| `20261003-171342_fixed_qwen3-4b_math500` | fixed B=512 | qwen3-4b | math500 | 120 | 86.7% | 3308 | 3308 | 1.0 | 511 | 2785 | 4% | - |
| `20261003-194351_greedy_qwq-32b_math500` | greedy unbudgeted | qwq-32b | math500 | 120 | 94.2% | 4242 | 4242 | 1.0 | 3828 | 402 | 0% | - |
| `20261003-214825_greedy_qwen3-4b_math500` | greedy unbudgeted | qwen3-4b | math500 | 120 | 90.0% | 4283 | 4283 | 1.0 | 3770 | 500 | 0% | - |
| `20261003-234233_fixed_qwen3-4b_aime_combined` | fixed B=1024 | qwen3-4b | aime_combined | 120 | 45.8% | 10699 | 10699 | 1.0 | 1020 | 9633 | 22% | - |
| `20261003-234233_fixed_qwen3-4b_aime_combined` | fixed B=2048 | qwen3-4b | aime_combined | 120 | 49.2% | 11324 | 11324 | 1.0 | 2039 | 9240 | 13% | - |
| `20261005-175510_sc_r1-distill-7b_math500` | sc B=2048 N=4 | r1-distill-7b | math500 | 120 | 91.7% | 12113 | 3028 | 4.0 | 6130 | 5939 | 1% | - |
| `20261005-200623_fixed_qwq-32b_math500` | fixed B=128 | qwq-32b | math500 | 120 | 65.8% | 2979 | 2979 | 1.0 | 128 | 2843 | 5% | - |
| `20261005-200623_fixed_qwq-32b_math500` | fixed B=256 | qwq-32b | math500 | 50 | 70.0% | 1666 | 1666 | 1.0 | 256 | 1406 | 2% | - |
| `20261006-010121_selfbudget_r1-distill-7b_math500` | selfbudget B=8192 | r1-distill-7b | math500 | 20 | 90.0% | 1610 | 1481 | 1.2 | 1316 | 289 | 0% | - |
| `20261006-011156_selfbudget_r1-distill-7b_math500` | selfbudget B=8192 | r1-distill-7b | math500 | 17 | 100.0% | 1508 | 1508 | 1.0 | 1268 | 232 | 0% | - |
| `20261006-011953_greedy_qwen3.8-27b_math500` | greedy unbudgeted | qwen3.8-27b | math500 | 120 | 80.0% | 1343 | 1343 | 1.0 | 1159 | 176 | 0% | - |
| `20261006-012002_selfbudget_r1-distill-7b_math500` | selfbudget B=8192 | r1-distill-7b | math500 | 20 | 80.0% | 1425 | 1425 | 1.0 | 1137 | 283 | 0% | - |
| `20261006-021147_fixed_qwen3.8-27b_math500` | fixed B=128 | qwen3.8-27b | math500 | 120 | 76.7% | 325 | 325 | 1.0 | 110 | 211 | 0% | - |
| `20261006-021147_fixed_qwen3.8-27b_math500` | fixed B=256 | qwen3.8-27b | math500 | 120 | 75.8% | 522 | 522 | 1.0 | 183 | 336 | 0% | - |
| `20261006-021147_fixed_qwen3.8-27b_math500` | fixed B=512 | qwen3.8-27b | math500 | 120 | 74.2% | 505 | 505 | 1.0 | 269 | 233 | 0% | - |
| `20261006-021147_fixed_qwen3.8-27b_math500` | fixed B=1024 | qwen3.8-27b | math500 | 120 | 75.8% | 736 | 736 | 1.0 | 386 | 346 | 1% | - |
| `20261006-021147_fixed_qwen3.8-27b_math500` | fixed B=2048 | qwen3.8-27b | math500 | 120 | 82.5% | 792 | 792 | 1.0 | 550 | 238 | 0% | - |
| `20261006-021147_fixed_qwen3.8-27b_math500` | fixed B=4096 | qwen3.8-27b | math500 | 120 | 82.5% | 995 | 995 | 1.0 | 732 | 258 | 1% | - |
| `20261006-022053_selfbudget_qwen3-4b_math500` | selfbudget B=8192 | qwen3-4b | math500 | 20 | 95.0% | 3433 | 2943 | 1.2 | 2960 | 456 | 0% | - |
| `20261006-030316_selfbudget_qwen3-4b_math500` | selfbudget B=8192 | qwen3-4b | math500 | 20 | 95.0% | 2958 | 2472 | 1.2 | 2573 | 376 | 0% | - |
| `20261006-033047_sc_qwen3-4b_math500` | sc B=256 N=4 | qwen3-4b | math500 | 120 | 89.2% | 14569 | 3642 | 4.0 | 1022 | 13491 | 3% | - |
| `20261006-044148_greedy_qwq-32b_aime_combined` | greedy unbudgeted | qwq-32b | aime_combined | 20 | 65.0% | 13142 | 13142 | 1.0 | 12587 | 516 | 0% | - |
| `20261006-100044_sc_qwen3-4b_math500` | sc B=2048 N=4 | qwen3-4b | math500 | 120 | 90.8% | 14868 | 3717 | 4.0 | 7145 | 7663 | 2% | - |
| `20261006-162635_sc_r1-distill-7b_math500` | sc B=256 N=4 | r1-distill-7b | math500 | 120 | 91.7% | 8626 | 2157 | 4.0 | 1011 | 7590 | 2% | - |
| `20261006-211211_fixed_qwen3-4b_math500` | fixed B=64 | qwen3-4b | math500 | 120 | 90.0% | 4009 | 4009 | 1.0 | 64 | 3933 | 5% | - |
| `20261006-211211_fixed_qwen3-4b_math500` | fixed B=96 | qwen3-4b | math500 | 120 | 88.3% | 3740 | 3740 | 1.0 | 96 | 3633 | 8% | - |
| `20261006-211211_fixed_qwen3-4b_math500` | fixed B=128 | qwen3-4b | math500 | 120 | 88.3% | 3742 | 3742 | 1.0 | 128 | 3603 | 4% | - |
| `20261006-211211_fixed_qwen3-4b_math500` | fixed B=192 | qwen3-4b | math500 | 120 | 91.7% | 3642 | 3642 | 1.0 | 192 | 3436 | 4% | - |
| `20261006-211211_fixed_qwen3-4b_math500` | fixed B=256 | qwen3-4b | math500 | 120 | 88.3% | 3856 | 3856 | 1.0 | 255 | 3586 | 8% | - |
| `20261006-211211_fixed_qwen3-4b_math500` | fixed B=384 | qwen3-4b | math500 | 120 | 90.0% | 3404 | 3404 | 1.0 | 383 | 3008 | 3% | - |
| `20261006-211211_fixed_qwen3-4b_math500` | fixed B=512 | qwen3-4b | math500 | 120 | 90.0% | 3079 | 3079 | 1.0 | 511 | 2557 | 4% | - |
| `20261006-211211_fixed_qwen3-4b_math500` | fixed B=768 | qwen3-4b | math500 | 120 | 87.5% | 3404 | 3404 | 1.0 | 767 | 2626 | 3% | - |
| `20261007-153208_sysbudget_qwen3-4b_math500` | sysbudget B=-1 | qwen3-4b | math500 | 120 | 92.5% | 9481 | 3160 | 3.0 | 8345 | 1089 | 0% | - |
| `20261012-213022_sc_qwen3-4b_aime_combined` | sc B=2048 N=4 | qwen3-4b | aime_combined | 25 | 52.0% | 40979 | 10338 | 3.9 | 7925 | 32863 | 16% | - |
| `20261030-132442_fixed_r1-distill-7b_math500_seed9109-fixed` | fixed B=128 | r1-distill-7b | math500_seed9109-fixed | 120 | 89.2% | 2229 | 2229 | 1.0 | 128 | 2094 | 1% | - |
| `20261030-132442_fixed_r1-distill-7b_math500_seed9109-fixed` | fixed B=256 | r1-distill-7b | math500_seed9109-fixed | 120 | 87.5% | 1634 | 1634 | 1.0 | 252 | 1377 | 1% | - |
| `20261030-132442_fixed_r1-distill-7b_math500_seed9109-fixed` | fixed B=512 | r1-distill-7b | math500_seed9109-fixed | 120 | 90.8% | 2190 | 2190 | 1.0 | 499 | 1664 | 2% | - |
| `20261030-165757_greedy_r1-distill-7b_math500_seed9109-greedy` | greedy unbudgeted | r1-distill-7b | math500_seed9109-greedy | 120 | 90.8% | 3291 | 3291 | 1.0 | 2944 | 339 | 0% | - |
| `osc-20261029-181542-sc-aime30` | sc B=2048 N=4 | qwen3-4b | aime_combined | 27 | 66.7% | 40209 | 10476 | 3.7 | 7847 | 32327 | 7% | - |
| `osc-20261029-183758-sc-aime30` | sc B=2048 N=4 | qwen3-4b | aime_combined | 30 | 66.7% | 41065 | 10266 | 4.0 | 8382 | 32654 | 3% | - |
| `osc-20261029-183758-sc-math500-30q` | sc B=2048 N=4 | qwen3-4b | math500 | 30 | 93.3% | 14007 | 3502 | 4.0 | 7228 | 6758 | 0% | - |
| `osc-20261029-225041-sc-aime-n60` | sc B=2048 N=4 | qwen3-4b | aime_combined | 22 | 63.6% | 34926 | 9023 | 3.7 | 7788 | 27110 | 9% | - |
| `osc-20261029-225258-sc-math500-n60` | sc B=2048 N=4 | qwen3-4b | math500 | 60 | 95.0% | 13247 | 3312 | 4.0 | 7482 | 5745 | 0% | - |
| `osc-20261029-230614-sc-aime-n60` | sc B=2048 N=4 | qwen3-4b | aime_combined | 60 | 56.7% | 41557 | 10389 | 4.0 | 8319 | 33211 | 7% | - |
| `osc-qwq-20261030-144246-b128` | fixed B=128 | qwq-32b | math500 | 120 | 74.2% | 3070 | 3070 | 1.0 | 136 | 2934 | 2% | - |
| `osc-qwq-20261030-144248-b256` | fixed B=256 | qwq-32b | math500 | 120 | 69.2% | 3260 | 3260 | 1.0 | 264 | 2996 | 3% | - |
| `osc-qwq-20261030-151504-b512` | fixed B=512 | qwq-32b | math500 | 120 | 67.5% | 3024 | 3024 | 1.0 | 518 | 2506 | 2% | - |
| `osc-qwq-20261030-151718-b1024` | fixed B=1024 | qwq-32b | math500 | 120 | 60.0% | 2907 | 2907 | 1.0 | 1022 | 1886 | 2% | - |
| `osc-qwq-20261030-154804-b2048` | fixed B=2048 | qwq-32b | math500 | 120 | 73.3% | 3397 | 3397 | 1.0 | 1834 | 1563 | 2% | - |
| `osc-qwq-20261030-154821-b4096` | fixed B=4096 | qwq-32b | math500 | 120 | 85.8% | 3683 | 3683 | 1.0 | 2685 | 998 | 0% | - |
| `osc-qwq-20261030-162357-unbudgeted` | greedy unbudgeted | qwq-32b | math500 | 120 | 91.7% | 4344 | 4344 | 1.0 | 3965 | 379 | 0% | - |
| `osc-qwq-20261031-152848-b1536` | fixed B=1536 | qwq-32b | math500 | 117 | 71.8% | 2994 | 2994 | 1.0 | 1468 | 1527 | 1% | - |
| `osc-qwq-20261031-152848-b768` | fixed B=768 | qwq-32b | math500 | 120 | 67.5% | 2996 | 2996 | 1.0 | 777 | 2219 | 3% | - |
| `seed1123-fixed` | fixed B=128 | r1-distill-7b | math500 | 120 | 86.7% | 2275 | 2275 | 1.0 | 128 | 2142 | 3% | - |
| `seed1123-fixed` | fixed B=256 | r1-distill-7b | math500 | 120 | 85.0% | 2004 | 2004 | 1.0 | 251 | 1744 | 1% | - |
| `seed1123-fixed` | fixed B=512 | r1-distill-7b | math500 | 120 | 89.2% | 2441 | 2441 | 1.0 | 489 | 1943 | 2% | - |
| `seed1123-greedy` | greedy unbudgeted | r1-distill-7b | math500 | 120 | 90.8% | 3352 | 3352 | 1.0 | 3013 | 330 | 0% | - |
| `tempT03-b256` | fixed B=256 | r1-distill-7b | math500 | 120 | 86.7% | 1927 | 1927 | 1.0 | 252 | 1669 | 2% | - |
| `tempT09-b256` | fixed B=256 | r1-distill-7b | math500 | 120 | 89.2% | 2012 | 2012 | 1.0 | 249 | 1756 | 1% | - |
