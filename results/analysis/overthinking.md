# Answer-channel blowup (overthinking evidence)

When forced commitment is applied too early the model stops reasoning but does not stop generating: it pads the answer, so total cost rises instead of falling.

Qualifying questions: 2629

| run | id | level | budget | reason tok | answer tok | finish | correct | gold | pred |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| osc-20261029-230614-sc-aime-n6 | aime_validation:2 | None | 2048 | 8206 | **57326** | length | False | 150 | 1 |
| osc-20261029-181542-sc-aime30 | aime_validation:2 | None | 2048 | 8257 | **57275** | length | False | 150 | 2 |
| osc-20261029-183758-sc-aime30 | aime_validation:2 | None | 2048 | 8279 | **57253** | length | False | 150 | 3.732 |
| osc-20261029-230614-sc-aime-n6 | aime_validation:48 | None | 2048 | 8415 | **57117** | length | False | 247 | 484 |
| osc-20261029-181542-sc-aime30 | aime2024:2024-II-14 | None | 2048 | 8622 | **56882** | length | True | 211 | 211 |
| osc-20261029-225041-sc-aime-n6 | aime_validation:2 | None | 2048 | 8645 | **56825** | length | False | 150 | 2 |
| osc-20261029-183758-sc-aime30 | aime2024:2024-II-14 | None | 2048 | 8754 | **56749** | length | False | 211 | 1 |
| 20261012-213022_sc_qwen3-4b_ai | aime2024:2024-II-14 | None | 2048 | 8145 | **56513** | length | False | 211 | 12 |
| 20261006-100044_sc_qwen3-4b_ma | 103 | 5 | 2048 | 8192 | **56414** | length | False | (3,4] | 1 |
| 20261006-033047_sc_qwen3-4b_ma | 340 | 3 | 256 | 1018 | **56242** | stop | False | 55^\circ | 67 |
| osc-20261029-225041-sc-aime-n6 | aime_validation:4 | None | 2048 | 8223 | **56149** | length | False | 392 | 9999 |
| osc-20261029-181542-sc-aime30 | aime_validation:18 | None | 2048 | 8321 | **56075** | answer_cap | False | 23 | 11 |
| osc-20261029-225041-sc-aime-n6 | aime2024:2024-II-14 | None | 2048 | 8739 | **56068** | answer_cap | True | 211 | 211 |
| osc-20261029-181542-sc-aime30 | aime_validation:6 | None | 2048 | 9234 | **56050** | length | True | 33 | 33 |
| 20261012-213022_sc_qwen3-4b_ai | aime2024:2024-II-11 | None | 2048 | 8189 | **55989** | length | False | 601 | 100 |
| osc-20261029-225041-sc-aime-n6 | aime_validation:6 | None | 2048 | 9606 | **55678** | length | False | 33 | 1 |
| osc-20261029-230614-sc-aime-n6 | aime_validation:16 | None | 2048 | 8252 | **55554** | length | False | 4 | 2 |
| 20261012-213022_sc_qwen3-4b_ai | aime2024:2024-II-7 | None | 2048 | 8067 | **55454** | length | False | 699 | 1 |
| osc-20261029-230614-sc-aime-n6 | aime_validation:42 | None | 2048 | 8695 | **55433** | length | True | 49 | 49 |
| osc-20261029-230614-sc-aime-n6 | aime_validation:52 | None | 2048 | 8580 | **54220** | stop | True | 585 | 585 |
| 20261006-033047_sc_qwen3-4b_ma | 43 | 5 | 256 | 1024 | **54044** | stop | True | 70 \sqrt{2} | 70\sqrt{2} |
| 20261006-100044_sc_qwen3-4b_ma | 340 | 3 | 2048 | 8178 | **53483** | length | False | 55^\circ | 0 |
| 20261006-033047_sc_qwen3-4b_ma | 136 | 5 | 256 | 1018 | **53386** | length | False | 64 | 14 |
| 20261006-162635_sc_r1-distill- | 308 | 5 | 256 | 1024 | **53222** | answer_cap | False | 1+2\sqrt{3} | 1 |
| osc-20261029-183758-sc-aime30 | aime_validation:42 | None | 2048 | 8627 | **53002** | stop | True | 49 | 49 |
| osc-20261029-183758-sc-aime30 | aime_validation:6 | None | 2048 | 9537 | **52930** | stop | True | 33 | 33 |
| osc-20261029-183758-sc-aime30 | aime_validation:82 | None | 2048 | 8197 | **52915** | length | False | 236 | 3 |
| 20261006-033047_sc_qwen3-4b_ma | 308 | 5 | 256 | 1024 | **52302** | answer_cap | False | 1+2\sqrt{3} | 0 |
| osc-20261029-230614-sc-aime-n6 | aime_validation:36 | None | 2048 | 8307 | **52114** | length | False | 349 | 0 |
| 20261006-033047_sc_qwen3-4b_ma | 166 | 5 | 256 | 1021 | **51903** | answer_cap | False | \frac{270}7\ | \dfrac{270}{ |
| osc-20261029-230614-sc-aime-n6 | aime2024:2024-I-5 | None | 2048 | 8252 | **51793** | stop | True | 104 | 104 |
| osc-20261029-230614-sc-aime-n6 | aime_validation:50 | None | 2048 | 8253 | **51622** | answer_cap | False | 751 | 16 |
| osc-20261029-230614-sc-aime-n6 | aime_validation:82 | None | 2048 | 8201 | **51610** | stop | True | 236 | 236 |
| 20261012-213022_sc_qwen3-4b_ai | aime2024:2024-II-12 | None | 2048 | 8172 | **51191** | length | False | 23 | 432 |
| 20261012-213022_sc_qwen3-4b_ai | aime2024:2024-II-2 | None | 2048 | 8192 | **50301** | stop | True | 236 | 236 |
| 20261006-033047_sc_qwen3-4b_ma | 103 | 5 | 256 | 1024 | **49817** | stop | False | (3,4] | 2 |
| 20261006-162635_sc_r1-distill- | 400 | 5 | 256 | 1024 | **49815** | answer_cap | False | \frac{14}{3} | 14 |
| 20261006-100044_sc_qwen3-4b_ma | 308 | 5 | 2048 | 8131 | **49258** | answer_cap | False | 1+2\sqrt{3} | 2 |
| osc-20261029-230614-sc-aime-n6 | aime_validation:58 | None | 2048 | 9055 | **49209** | stop | True | 24 | 24 |
| 20261006-100044_sc_qwen3-4b_ma | 400 | 5 | 2048 | 8189 | **48820** | answer_cap | False | \frac{14}{3} | 1 |

Median answer/reasoning token ratio: 8.98
