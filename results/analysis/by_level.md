# Behaviour by MATH difficulty level

Allocation should spend more compute on L5 than L1. If it does not, the estimator is not reading difficulty.

Medians are reported next to means on purpose: hard-question token counts are right-skewed, and a single question that runs to the context limit moves a 6-question mean by thousands of tokens while the median barely moves.

| run | level | n | acc | tok/query (mean) | tok/query (median) | reasoning tok |
| --- | --- | --- | --- | --- | --- | --- |
| greedy unbudgeted r1-distill-1.5b | 1 | 4 | 75% | 2058 | 2072 | 1796 |
| greedy unbudgeted r1-distill-1.5b | 2 | 4 | 100% | 1700 | 1662 | 1386 |
| greedy unbudgeted r1-distill-1.5b | 3 | 4 | 100% | 3855 | 3432 | 3586 |
| greedy unbudgeted r1-distill-1.5b | 4 | 4 | 100% | 3131 | 2702 | 2692 |
| greedy unbudgeted r1-distill-1.5b | 5 | 4 | 75% | 5221 | 4823 | 4850 |
| fixed B=1024 r1-distill-1.5b | 1 | 4 | 75% | 1235 | 1262 | 978 |
| fixed B=1024 r1-distill-1.5b | 2 | 4 | 100% | 1161 | 1188 | 1019 |
| fixed B=1024 r1-distill-1.5b | 3 | 4 | 100% | 1242 | 1245 | 1022 |
| fixed B=1024 r1-distill-1.5b | 4 | 4 | 100% | 1295 | 1278 | 1023 |
| fixed B=1024 r1-distill-1.5b | 5 | 4 | 50% | 1095 | 1151 | 1012 |
| fixed B=4096 r1-distill-1.5b | 1 | 4 | 75% | 2480 | 2350 | 2233 |
| fixed B=4096 r1-distill-1.5b | 2 | 4 | 100% | 2083 | 1531 | 1844 |
| fixed B=4096 r1-distill-1.5b | 3 | 4 | 100% | 1895 | 1559 | 1686 |
| fixed B=4096 r1-distill-1.5b | 4 | 4 | 100% | 2103 | 1596 | 1800 |
| fixed B=4096 r1-distill-1.5b | 5 | 4 | 75% | 3072 | 3910 | 3809 |
| sc B=2048 N=4 r1-distill-1.5b | 1 | 4 | 75% | 7530 | 7296 | 7381 |
| sc B=2048 N=4 r1-distill-1.5b | 2 | 4 | 100% | 7116 | 7536 | 5930 |
| sc B=2048 N=4 r1-distill-1.5b | 3 | 4 | 100% | 7045 | 8092 | 6025 |
| sc B=2048 N=4 r1-distill-1.5b | 4 | 4 | 100% | 7241 | 6884 | 6595 |
| sc B=2048 N=4 r1-distill-1.5b | 5 | 4 | 50% | 7018 | 7348 | 8158 |
| adaptive B=mixed(1024) probe=2048 r1-distill-1.5b | 1 | 4 | 75% | 5450 | 3746 | 4446 |
| adaptive B=mixed(1024) probe=2048 r1-distill-1.5b | 2 | 4 | 100% | 4725 | 4692 | 3973 |
| adaptive B=mixed(1024) probe=2048 r1-distill-1.5b | 3 | 4 | 100% | 4218 | 4520 | 3336 |
| adaptive B=mixed(1024) probe=2048 r1-distill-1.5b | 4 | 4 | 100% | 5762 | 5558 | 4735 |
| adaptive B=mixed(1024) probe=2048 r1-distill-1.5b | 5 | 4 | 75% | 10934 | 11312 | 8172 |
| greedy unbudgeted r1-distill-7b | 1 | 6 | 100% | 1930 | 2171 | 1644 |
| greedy unbudgeted r1-distill-7b | 2 | 6 | 83% | 936 | 864 | 660 |
| greedy unbudgeted r1-distill-7b | 3 | 6 | 100% | 2385 | 2304 | 2060 |
| greedy unbudgeted r1-distill-7b | 4 | 6 | 83% | 2184 | 1919 | 1730 |
| greedy unbudgeted r1-distill-7b | 5 | 6 | 50% | 10361 | 11560 | 10080 |
| fixed B=1024 r1-distill-7b | 1 | 6 | 83% | 1328 | 1356 | 731 |
| fixed B=1024 r1-distill-7b | 2 | 6 | 100% | 866 | 904 | 649 |
| fixed B=1024 r1-distill-7b | 3 | 6 | 100% | 1669 | 1717 | 1019 |
| fixed B=1024 r1-distill-7b | 4 | 6 | 83% | 1624 | 1624 | 1020 |
| fixed B=1024 r1-distill-7b | 5 | 6 | 50% | 2064 | 2125 | 1024 |
| fixed B=2048 r1-distill-7b | 1 | 6 | 100% | 1451 | 1581 | 1186 |
| fixed B=2048 r1-distill-7b | 2 | 6 | 83% | 1127 | 1194 | 844 |
| fixed B=2048 r1-distill-7b | 3 | 6 | 100% | 1840 | 1652 | 1341 |
| fixed B=2048 r1-distill-7b | 4 | 6 | 83% | 2377 | 2164 | 1725 |
| fixed B=2048 r1-distill-7b | 5 | 6 | 50% | 2719 | 3062 | 1886 |
| fixed B=4096 r1-distill-7b | 1 | 6 | 100% | 1416 | 1142 | 1132 |
| fixed B=4096 r1-distill-7b | 2 | 6 | 83% | 1364 | 1323 | 1066 |
| fixed B=4096 r1-distill-7b | 3 | 6 | 100% | 1958 | 1536 | 1643 |
| fixed B=4096 r1-distill-7b | 4 | 6 | 83% | 2394 | 2270 | 1961 |
| fixed B=4096 r1-distill-7b | 5 | 6 | 50% | 4728 | 4846 | 3832 |
| sc B=2048 N=4 r1-distill-7b | 1 | 6 | 100% | 6386 | 6993 | 5127 |
| sc B=2048 N=4 r1-distill-7b | 2 | 6 | 83% | 5345 | 5377 | 4220 |
| sc B=2048 N=4 r1-distill-7b | 3 | 6 | 100% | 7084 | 6969 | 5657 |
| sc B=2048 N=4 r1-distill-7b | 4 | 6 | 100% | 8488 | 7537 | 6241 |
| sc B=2048 N=4 r1-distill-7b | 5 | 6 | 50% | 11559 | 11460 | 7824 |
| adaptive B=mixed(1024) probe=4096 r1-distill-7b | 1 | 6 | 100% | 4110 | 4396 | 3299 |
| adaptive B=mixed(1024) probe=4096 r1-distill-7b | 2 | 6 | 83% | 4311 | 4034 | 3282 |
| adaptive B=mixed(1024) probe=4096 r1-distill-7b | 3 | 6 | 100% | 5464 | 4789 | 4326 |
| adaptive B=mixed(1024) probe=4096 r1-distill-7b | 4 | 6 | 83% | 6091 | 5205 | 4436 |
| adaptive B=mixed(1024) probe=4096 r1-distill-7b | 5 | 6 | 50% | 16585 | 17674 | 12436 |
| adaptive B=mixed(1024) alloc-only probe=1024 r1-distill-7b | 1 | 6 | 100% | 1511 | 1365 | 914 |
| adaptive B=mixed(1024) alloc-only probe=1024 r1-distill-7b | 2 | 6 | 83% | 1266 | 1258 | 896 |
| adaptive B=mixed(1024) alloc-only probe=1024 r1-distill-7b | 3 | 6 | 83% | 1652 | 1492 | 988 |
| adaptive B=mixed(1024) alloc-only probe=1024 r1-distill-7b | 4 | 6 | 83% | 1592 | 1467 | 1014 |
| adaptive B=mixed(1024) alloc-only probe=1024 r1-distill-7b | 5 | 6 | 33% | 2159 | 2183 | 1024 |
| adaptive B=mixed(1024) probe=4096 r1-distill-7b | 1 | 6 | 100% | 5180 | 5615 | 4394 |
| adaptive B=mixed(1024) probe=4096 r1-distill-7b | 2 | 6 | 83% | 3171 | 3572 | 2292 |
| adaptive B=mixed(1024) probe=4096 r1-distill-7b | 3 | 6 | 100% | 5926 | 5065 | 4844 |
| adaptive B=mixed(1024) probe=4096 r1-distill-7b | 4 | 6 | 100% | 8643 | 6402 | 6271 |
| adaptive B=mixed(1024) probe=4096 r1-distill-7b | 5 | 4 | 75% | 12770 | 8864 | 9468 |
| fixed B=1024 r1-distill-7b-q6k | 1 | 6 | 100% | 1095 | 1238 | 864 |
| fixed B=1024 r1-distill-7b-q6k | 2 | 6 | 83% | 1143 | 1222 | 879 |
| fixed B=1024 r1-distill-7b-q6k | 3 | 6 | 100% | 1914 | 1488 | 1024 |
| fixed B=1024 r1-distill-7b-q6k | 4 | 6 | 100% | 2088 | 1358 | 1013 |
| fixed B=1024 r1-distill-7b-q6k | 5 | 6 | 33% | 2770 | 1737 | 1024 |
| fixed B=2048 r1-distill-7b-q6k | 1 | 6 | 100% | 1646 | 1838 | 1428 |
| fixed B=2048 r1-distill-7b-q6k | 2 | 6 | 83% | 1450 | 1347 | 1160 |
| fixed B=2048 r1-distill-7b-q6k | 3 | 6 | 100% | 1684 | 1805 | 1250 |
| fixed B=2048 r1-distill-7b-q6k | 4 | 6 | 100% | 2224 | 1826 | 1537 |
| fixed B=2048 r1-distill-7b-q6k | 5 | 6 | 50% | 4913 | 3106 | 2047 |
| fixed B=4096 r1-distill-7b-q6k | 1 | 6 | 100% | 1927 | 1711 | 1624 |
| fixed B=4096 r1-distill-7b-q6k | 2 | 6 | 83% | 1420 | 1287 | 1088 |
| fixed B=4096 r1-distill-7b-q6k | 3 | 6 | 100% | 2061 | 1520 | 1699 |
| fixed B=4096 r1-distill-7b-q6k | 4 | 6 | 100% | 2086 | 1788 | 1608 |
| fixed B=4096 r1-distill-7b-q6k | 5 | 6 | 67% | 5352 | 4465 | 3416 |
| greedy unbudgeted r1-distill-7b-q6k | 1 | 6 | 100% | 1684 | 1732 | 1423 |
| greedy unbudgeted r1-distill-7b-q6k | 2 | 6 | 83% | 1512 | 1575 | 1234 |
| greedy unbudgeted r1-distill-7b-q6k | 3 | 6 | 100% | 2183 | 1994 | 1819 |
| greedy unbudgeted r1-distill-7b-q6k | 4 | 6 | 83% | 2960 | 2082 | 2474 |
| greedy unbudgeted r1-distill-7b-q6k | 5 | 6 | 83% | 5840 | 6043 | 5360 |
| fixed B=128 r1-distill-7b | 1 | 6 | 100% | 436 | 420 | 123 |
| fixed B=128 r1-distill-7b | 2 | 6 | 83% | 625 | 485 | 124 |
| fixed B=128 r1-distill-7b | 3 | 6 | 67% | 893 | 928 | 128 |
| fixed B=128 r1-distill-7b | 4 | 6 | 83% | 1031 | 1158 | 128 |
| fixed B=128 r1-distill-7b | 5 | 6 | 33% | 1166 | 1223 | 128 |
| fixed B=256 r1-distill-7b | 1 | 6 | 100% | 680 | 480 | 215 |
| fixed B=256 r1-distill-7b | 2 | 6 | 83% | 512 | 492 | 255 |
| fixed B=256 r1-distill-7b | 3 | 6 | 83% | 779 | 632 | 255 |
| fixed B=256 r1-distill-7b | 4 | 6 | 100% | 965 | 946 | 255 |
| fixed B=256 r1-distill-7b | 5 | 6 | 33% | 1245 | 1258 | 256 |
| fixed B=384 r1-distill-7b | 1 | 6 | 100% | 801 | 610 | 332 |
| fixed B=384 r1-distill-7b | 2 | 6 | 100% | 627 | 634 | 382 |
| fixed B=384 r1-distill-7b | 3 | 6 | 100% | 746 | 749 | 384 |
| fixed B=384 r1-distill-7b | 4 | 6 | 83% | 1145 | 1198 | 383 |
| fixed B=384 r1-distill-7b | 5 | 6 | 33% | 1384 | 1478 | 384 |
| fixed B=512 r1-distill-7b | 1 | 6 | 100% | 801 | 708 | 392 |
| fixed B=512 r1-distill-7b | 2 | 6 | 100% | 795 | 806 | 445 |
| fixed B=512 r1-distill-7b | 3 | 6 | 100% | 1121 | 1106 | 475 |
| fixed B=512 r1-distill-7b | 4 | 6 | 100% | 1196 | 1240 | 508 |
| fixed B=512 r1-distill-7b | 5 | 6 | 50% | 1430 | 1578 | 512 |
| fixed B=768 r1-distill-7b | 1 | 6 | 100% | 974 | 1033 | 671 |
| fixed B=768 r1-distill-7b | 2 | 6 | 83% | 1046 | 1014 | 737 |
| fixed B=768 r1-distill-7b | 3 | 6 | 83% | 1230 | 1182 | 768 |
| fixed B=768 r1-distill-7b | 4 | 6 | 83% | 1583 | 1605 | 765 |
| fixed B=768 r1-distill-7b | 5 | 6 | 33% | 1808 | 1846 | 768 |
| fixed B=256 r1-distill-7b-q6k | 1 | 6 | 100% | 554 | 466 | 235 |
| fixed B=256 r1-distill-7b-q6k | 2 | 6 | 100% | 814 | 816 | 234 |
| fixed B=256 r1-distill-7b-q6k | 3 | 6 | 67% | 696 | 547 | 256 |
| fixed B=256 r1-distill-7b-q6k | 4 | 6 | 100% | 1120 | 1188 | 256 |
| fixed B=256 r1-distill-7b-q6k | 5 | 6 | 17% | 1176 | 1246 | 256 |
| fixed B=512 r1-distill-7b-q6k | 1 | 6 | 100% | 776 | 793 | 452 |
| fixed B=512 r1-distill-7b-q6k | 2 | 6 | 83% | 758 | 722 | 409 |
| fixed B=512 r1-distill-7b-q6k | 3 | 6 | 83% | 1193 | 1192 | 510 |
| fixed B=512 r1-distill-7b-q6k | 4 | 4 | 100% | 1514 | 1594 | 510 |
| fixed B=128 r1-distill-7b | 1 | 6 | 100% | 676 | 396 | 126 |
| fixed B=128 r1-distill-7b | 2 | 6 | 100% | 499 | 368 | 128 |
| fixed B=128 r1-distill-7b | 3 | 6 | 83% | 789 | 504 | 128 |
| fixed B=128 r1-distill-7b | 4 | 6 | 83% | 1086 | 708 | 128 |
| fixed B=128 r1-distill-7b | 5 | 6 | 50% | 7052 | 5766 | 128 |
| fixed B=256 r1-distill-7b | 1 | 6 | 100% | 671 | 496 | 231 |
| fixed B=256 r1-distill-7b | 2 | 6 | 83% | 688 | 542 | 254 |
| fixed B=256 r1-distill-7b | 3 | 6 | 100% | 1275 | 1394 | 256 |
| fixed B=256 r1-distill-7b | 4 | 6 | 83% | 852 | 778 | 255 |
| fixed B=256 r1-distill-7b | 5 | 6 | 67% | 2836 | 1850 | 256 |
| fixed B=384 r1-distill-7b | 1 | 6 | 100% | 731 | 692 | 352 |
| fixed B=384 r1-distill-7b | 2 | 6 | 83% | 949 | 696 | 382 |
| fixed B=384 r1-distill-7b | 3 | 6 | 83% | 989 | 822 | 384 |
| fixed B=384 r1-distill-7b | 4 | 6 | 100% | 1197 | 994 | 383 |
| fixed B=384 r1-distill-7b | 5 | 6 | 67% | 4952 | 3226 | 384 |
| fixed B=512 r1-distill-7b | 1 | 6 | 100% | 916 | 804 | 446 |
| fixed B=512 r1-distill-7b | 2 | 6 | 83% | 824 | 718 | 507 |
| fixed B=512 r1-distill-7b | 3 | 6 | 83% | 1206 | 981 | 512 |
| fixed B=512 r1-distill-7b | 4 | 6 | 100% | 1324 | 1343 | 510 |
| fixed B=512 r1-distill-7b | 5 | 6 | 67% | 6875 | 6562 | 512 |
| fixed B=768 r1-distill-7b | 1 | 6 | 100% | 1063 | 948 | 658 |
| fixed B=768 r1-distill-7b | 2 | 6 | 100% | 1072 | 1088 | 760 |
| fixed B=768 r1-distill-7b | 3 | 6 | 100% | 1478 | 1249 | 758 |
| fixed B=768 r1-distill-7b | 4 | 6 | 100% | 1537 | 1562 | 766 |
| fixed B=768 r1-distill-7b | 5 | 6 | 67% | 6066 | 4662 | 763 |
| fixed B=128 r1-distill-7b-q6k | 1 | 6 | 100% | 550 | 362 | 128 |
| fixed B=128 r1-distill-7b-q6k | 2 | 6 | 100% | 665 | 622 | 122 |
| fixed B=128 r1-distill-7b-q6k | 3 | 6 | 83% | 738 | 523 | 128 |
| fixed B=128 r1-distill-7b-q6k | 4 | 6 | 83% | 1023 | 868 | 128 |
| fixed B=128 r1-distill-7b-q6k | 5 | 6 | 83% | 5749 | 4164 | 128 |
| fixed B=256 r1-distill-7b-q6k | 1 | 6 | 100% | 495 | 450 | 208 |
| fixed B=256 r1-distill-7b-q6k | 2 | 6 | 83% | 645 | 664 | 255 |
| fixed B=256 r1-distill-7b-q6k | 3 | 6 | 83% | 894 | 647 | 256 |
| fixed B=256 r1-distill-7b-q6k | 4 | 6 | 100% | 1290 | 1196 | 256 |
| fixed B=256 r1-distill-7b-q6k | 5 | 6 | 83% | 3360 | 968 | 255 |
| fixed B=384 r1-distill-7b-q6k | 1 | 6 | 100% | 819 | 678 | 343 |
| fixed B=384 r1-distill-7b-q6k | 2 | 6 | 83% | 872 | 748 | 349 |
| fixed B=384 r1-distill-7b-q6k | 3 | 6 | 100% | 1823 | 1068 | 382 |
| fixed B=384 r1-distill-7b-q6k | 4 | 6 | 100% | 1195 | 1250 | 383 |
| fixed B=384 r1-distill-7b-q6k | 5 | 6 | 83% | 4507 | 3351 | 384 |
| fixed B=512 r1-distill-7b-q6k | 1 | 6 | 100% | 988 | 830 | 439 |
| fixed B=512 r1-distill-7b-q6k | 2 | 6 | 100% | 686 | 693 | 389 |
| fixed B=512 r1-distill-7b-q6k | 3 | 6 | 100% | 1029 | 822 | 512 |
| fixed B=512 r1-distill-7b-q6k | 4 | 6 | 100% | 1315 | 1052 | 510 |
| fixed B=512 r1-distill-7b-q6k | 5 | 6 | 50% | 4426 | 4164 | 470 |
| fixed B=128 r1-distill-7b | 1 | 24 | 96% | 825 | 496 | 128 |
| fixed B=128 r1-distill-7b | 2 | 24 | 92% | 891 | 629 | 124 |
| fixed B=128 r1-distill-7b | 3 | 24 | 96% | 1615 | 639 | 128 |
| fixed B=128 r1-distill-7b | 4 | 24 | 83% | 2286 | 1391 | 128 |
| fixed B=128 r1-distill-7b | 5 | 24 | 71% | 5123 | 3118 | 128 |
| fixed B=256 r1-distill-7b | 1 | 24 | 88% | 1057 | 514 | 256 |
| fixed B=256 r1-distill-7b | 2 | 24 | 92% | 958 | 698 | 244 |
| fixed B=256 r1-distill-7b | 3 | 24 | 96% | 1937 | 876 | 246 |
| fixed B=256 r1-distill-7b | 4 | 24 | 75% | 1936 | 931 | 256 |
| fixed B=256 r1-distill-7b | 5 | 24 | 79% | 3683 | 2382 | 256 |
| fixed B=512 r1-distill-7b | 1 | 24 | 92% | 1342 | 798 | 483 |
| fixed B=512 r1-distill-7b | 2 | 24 | 96% | 956 | 758 | 471 |
| fixed B=512 r1-distill-7b | 3 | 24 | 92% | 2045 | 947 | 512 |
| fixed B=512 r1-distill-7b | 4 | 24 | 83% | 2494 | 1490 | 511 |
| fixed B=512 r1-distill-7b | 5 | 24 | 79% | 4592 | 2571 | 511 |
| fixed B=128 r1-distill-7b-q6k | 1 | 24 | 96% | 878 | 382 | 127 |
| fixed B=128 r1-distill-7b-q6k | 2 | 24 | 96% | 783 | 480 | 128 |
| fixed B=128 r1-distill-7b-q6k | 3 | 24 | 79% | 1825 | 522 | 128 |
| fixed B=128 r1-distill-7b-q6k | 4 | 24 | 75% | 1590 | 1223 | 128 |
| fixed B=128 r1-distill-7b-q6k | 5 | 24 | 83% | 4791 | 3068 | 128 |
| fixed B=256 r1-distill-7b-q6k | 1 | 24 | 88% | 1070 | 480 | 252 |
| fixed B=256 r1-distill-7b-q6k | 2 | 24 | 92% | 840 | 563 | 241 |
| fixed B=256 r1-distill-7b-q6k | 3 | 24 | 96% | 1467 | 696 | 256 |
| fixed B=256 r1-distill-7b-q6k | 4 | 24 | 79% | 1405 | 862 | 256 |
| fixed B=256 r1-distill-7b-q6k | 5 | 24 | 67% | 4286 | 1948 | 256 |
| fixed B=512 r1-distill-7b-q6k | 1 | 24 | 96% | 1300 | 886 | 512 |
| fixed B=512 r1-distill-7b-q6k | 2 | 24 | 92% | 1111 | 694 | 410 |
| fixed B=512 r1-distill-7b-q6k | 3 | 24 | 88% | 2081 | 1156 | 512 |
| fixed B=512 r1-distill-7b-q6k | 4 | 24 | 83% | 1780 | 1316 | 512 |
| fixed B=512 r1-distill-7b-q6k | 5 | 24 | 79% | 4573 | 2189 | 511 |
| greedy unbudgeted r1-distill-7b | 1 | 24 | 92% | 2015 | 1756 | 1735 |
| greedy unbudgeted r1-distill-7b | 2 | 24 | 96% | 1468 | 1526 | 1193 |
| greedy unbudgeted r1-distill-7b | 3 | 24 | 92% | 3037 | 1700 | 2663 |
| greedy unbudgeted r1-distill-7b | 4 | 24 | 83% | 3774 | 2456 | 3392 |
| greedy unbudgeted r1-distill-7b | 5 | 24 | 79% | 6597 | 4238 | 6212 |
| greedy unbudgeted r1-distill-7b-q6k | 1 | 24 | 100% | 2102 | 1547 | 1842 |
| greedy unbudgeted r1-distill-7b-q6k | 2 | 24 | 96% | 1600 | 1332 | 1330 |
| greedy unbudgeted r1-distill-7b-q6k | 3 | 24 | 100% | 3022 | 1886 | 2684 |
| greedy unbudgeted r1-distill-7b-q6k | 4 | 24 | 88% | 2812 | 2498 | 2385 |
| greedy unbudgeted r1-distill-7b-q6k | 5 | 24 | 83% | 6886 | 4594 | 6462 |
| greedy unbudgeted r1-distill-7b | 1 | 6 | 100% | 1705 | 1614 | 1450 |
| greedy unbudgeted r1-distill-7b | 2 | 6 | 83% | 1434 | 1301 | 1140 |
| greedy unbudgeted r1-distill-7b | 3 | 6 | 100% | 2189 | 2375 | 1875 |
| greedy unbudgeted r1-distill-7b | 4 | 6 | 100% | 2071 | 1900 | 1680 |
| greedy unbudgeted r1-distill-7b | 5 | 6 | 67% | 5816 | 6894 | 5334 |
| fixed B=128 qwen3-4b | 1 | 24 | 96% | 1962 | 1478 | 128 |
| fixed B=128 qwen3-4b | 2 | 24 | 88% | 1850 | 1348 | 128 |
| fixed B=128 qwen3-4b | 3 | 24 | 92% | 3607 | 2665 | 128 |
| fixed B=128 qwen3-4b | 4 | 24 | 92% | 4534 | 3762 | 128 |
| fixed B=128 qwen3-4b | 5 | 24 | 83% | 6949 | 5582 | 128 |
| fixed B=256 qwen3-4b | 1 | 24 | 96% | 1675 | 834 | 256 |
| fixed B=256 qwen3-4b | 2 | 24 | 100% | 1672 | 1376 | 255 |
| fixed B=256 qwen3-4b | 3 | 24 | 88% | 2958 | 1928 | 256 |
| fixed B=256 qwen3-4b | 4 | 24 | 88% | 3662 | 3344 | 255 |
| fixed B=256 qwen3-4b | 5 | 24 | 88% | 6999 | 5712 | 255 |
| fixed B=512 qwen3-4b | 1 | 24 | 92% | 1772 | 885 | 511 |
| fixed B=512 qwen3-4b | 2 | 24 | 92% | 1308 | 879 | 511 |
| fixed B=512 qwen3-4b | 3 | 24 | 83% | 3008 | 1598 | 511 |
| fixed B=512 qwen3-4b | 4 | 24 | 92% | 4000 | 3006 | 511 |
| fixed B=512 qwen3-4b | 5 | 24 | 75% | 6452 | 4892 | 510 |
| greedy unbudgeted qwq-32b | 1 | 24 | 92% | 2901 | 1996 | 2598 |
| greedy unbudgeted qwq-32b | 2 | 24 | 96% | 2173 | 1886 | 1869 |
| greedy unbudgeted qwq-32b | 3 | 24 | 100% | 4006 | 3098 | 3597 |
| greedy unbudgeted qwq-32b | 4 | 24 | 92% | 4596 | 3612 | 4128 |
| greedy unbudgeted qwq-32b | 5 | 24 | 92% | 7536 | 6250 | 6949 |
| greedy unbudgeted qwen3-4b | 1 | 24 | 96% | 2394 | 1781 | 2015 |
| greedy unbudgeted qwen3-4b | 2 | 24 | 92% | 2270 | 2206 | 1871 |
| greedy unbudgeted qwen3-4b | 3 | 24 | 96% | 3737 | 3033 | 3218 |
| greedy unbudgeted qwen3-4b | 4 | 24 | 92% | 4343 | 3644 | 3776 |
| greedy unbudgeted qwen3-4b | 5 | 24 | 75% | 8671 | 6342 | 7968 |
| sc B=2048 N=4 r1-distill-7b | 1 | 24 | 96% | 7116 | 6512 | 5243 |
| sc B=2048 N=4 r1-distill-7b | 2 | 24 | 96% | 6224 | 6014 | 4875 |
| sc B=2048 N=4 r1-distill-7b | 3 | 24 | 96% | 11461 | 6654 | 5936 |
| sc B=2048 N=4 r1-distill-7b | 4 | 24 | 88% | 12558 | 9549 | 6868 |
| sc B=2048 N=4 r1-distill-7b | 5 | 24 | 83% | 23204 | 18396 | 7728 |
| fixed B=128 qwq-32b | 1 | 24 | 62% | 1569 | 836 | 128 |
| fixed B=128 qwq-32b | 2 | 24 | 67% | 1090 | 528 | 128 |
| fixed B=128 qwq-32b | 3 | 24 | 62% | 2222 | 1060 | 128 |
| fixed B=128 qwq-32b | 4 | 24 | 79% | 3489 | 3881 | 128 |
| fixed B=128 qwq-32b | 5 | 24 | 58% | 6523 | 4948 | 128 |
| fixed B=256 qwq-32b | 1 | 24 | 67% | 1610 | 474 | 256 |
| fixed B=256 qwq-32b | 2 | 24 | 75% | 1787 | 1666 | 255 |
| fixed B=256 qwq-32b | 3 | 2 | 50% | 880 | 880 | 256 |
| selfbudget B=8192 r1-distill-7b | 1 | 4 | 75% | 940 | 946 | 628 |
| selfbudget B=8192 r1-distill-7b | 2 | 4 | 100% | 1532 | 1306 | 1350 |
| selfbudget B=8192 r1-distill-7b | 3 | 4 | 75% | 1196 | 1328 | 790 |
| selfbudget B=8192 r1-distill-7b | 4 | 4 | 100% | 931 | 874 | 711 |
| selfbudget B=8192 r1-distill-7b | 5 | 4 | 100% | 3450 | 2226 | 3098 |
| selfbudget B=8192 r1-distill-7b | 1 | 4 | 100% | 1226 | 1018 | 1109 |
| selfbudget B=8192 r1-distill-7b | 2 | 4 | 100% | 1252 | 1319 | 1082 |
| selfbudget B=8192 r1-distill-7b | 3 | 4 | 100% | 2131 | 1403 | 1866 |
| selfbudget B=8192 r1-distill-7b | 4 | 4 | 100% | 1379 | 1494 | 1066 |
| selfbudget B=8192 r1-distill-7b | 5 | 1 | 100% | 1680 | 1680 | 1066 |
| greedy unbudgeted qwen3.8-27b | 1 | 24 | 96% | 552 | 202 | 450 |
| greedy unbudgeted qwen3.8-27b | 2 | 24 | 79% | 262 | 196 | 170 |
| greedy unbudgeted qwen3.8-27b | 3 | 24 | 75% | 774 | 316 | 597 |
| greedy unbudgeted qwen3.8-27b | 4 | 24 | 75% | 1053 | 422 | 866 |
| greedy unbudgeted qwen3.8-27b | 5 | 24 | 75% | 4073 | 1968 | 3713 |
| selfbudget B=8192 r1-distill-7b | 1 | 4 | 50% | 504 | 398 | 329 |
| selfbudget B=8192 r1-distill-7b | 2 | 4 | 100% | 1418 | 704 | 1245 |
| selfbudget B=8192 r1-distill-7b | 3 | 4 | 75% | 1195 | 480 | 909 |
| selfbudget B=8192 r1-distill-7b | 4 | 4 | 100% | 676 | 634 | 445 |
| selfbudget B=8192 r1-distill-7b | 5 | 4 | 75% | 3331 | 2679 | 2756 |
| fixed B=128 qwen3.8-27b | 1 | 24 | 92% | 196 | 175 | 95 |
| fixed B=128 qwen3.8-27b | 2 | 24 | 75% | 191 | 186 | 94 |
| fixed B=128 qwen3.8-27b | 3 | 24 | 88% | 319 | 268 | 114 |
| fixed B=128 qwen3.8-27b | 4 | 24 | 67% | 336 | 305 | 121 |
| fixed B=128 qwen3.8-27b | 5 | 24 | 62% | 582 | 486 | 128 |
| fixed B=256 qwen3.8-27b | 1 | 24 | 88% | 246 | 208 | 140 |
| fixed B=256 qwen3.8-27b | 2 | 24 | 79% | 258 | 242 | 152 |
| fixed B=256 qwen3.8-27b | 3 | 24 | 88% | 417 | 317 | 180 |
| fixed B=256 qwen3.8-27b | 4 | 24 | 71% | 938 | 372 | 196 |
| fixed B=256 qwen3.8-27b | 5 | 24 | 54% | 753 | 590 | 246 |
| fixed B=512 qwen3.8-27b | 1 | 24 | 92% | 258 | 194 | 157 |
| fixed B=512 qwen3.8-27b | 2 | 24 | 71% | 290 | 201 | 199 |
| fixed B=512 qwen3.8-27b | 3 | 24 | 83% | 417 | 290 | 233 |
| fixed B=512 qwen3.8-27b | 4 | 24 | 67% | 527 | 432 | 312 |
| fixed B=512 qwen3.8-27b | 5 | 24 | 58% | 1035 | 828 | 442 |
| fixed B=1024 qwen3.8-27b | 1 | 24 | 79% | 291 | 176 | 187 |
| fixed B=1024 qwen3.8-27b | 2 | 24 | 75% | 304 | 202 | 205 |
| fixed B=1024 qwen3.8-27b | 3 | 24 | 88% | 520 | 317 | 343 |
| fixed B=1024 qwen3.8-27b | 4 | 24 | 67% | 594 | 428 | 419 |
| fixed B=1024 qwen3.8-27b | 5 | 24 | 71% | 1973 | 1291 | 778 |
| fixed B=2048 qwen3.8-27b | 1 | 24 | 96% | 338 | 196 | 242 |
| fixed B=2048 qwen3.8-27b | 2 | 24 | 75% | 267 | 198 | 177 |
| fixed B=2048 qwen3.8-27b | 3 | 24 | 79% | 629 | 330 | 452 |
| fixed B=2048 qwen3.8-27b | 4 | 24 | 79% | 783 | 424 | 600 |
| fixed B=2048 qwen3.8-27b | 5 | 24 | 83% | 1945 | 1892 | 1278 |
| fixed B=4096 qwen3.8-27b | 1 | 24 | 92% | 420 | 176 | 324 |
| fixed B=4096 qwen3.8-27b | 2 | 24 | 75% | 304 | 210 | 206 |
| fixed B=4096 qwen3.8-27b | 3 | 24 | 92% | 752 | 343 | 574 |
| fixed B=4096 qwen3.8-27b | 4 | 24 | 83% | 772 | 470 | 599 |
| fixed B=4096 qwen3.8-27b | 5 | 24 | 71% | 2730 | 1490 | 1956 |
| selfbudget B=8192 qwen3-4b | 1 | 4 | 100% | 1856 | 1443 | 1534 |
| selfbudget B=8192 qwen3-4b | 2 | 4 | 100% | 1718 | 1764 | 1357 |
| selfbudget B=8192 qwen3-4b | 3 | 4 | 75% | 4330 | 4078 | 3966 |
| selfbudget B=8192 qwen3-4b | 4 | 4 | 100% | 2932 | 1320 | 2570 |
| selfbudget B=8192 qwen3-4b | 5 | 4 | 100% | 6330 | 6141 | 5373 |
| selfbudget B=8192 qwen3-4b | 1 | 4 | 100% | 886 | 790 | 706 |
| selfbudget B=8192 qwen3-4b | 2 | 4 | 100% | 1244 | 1150 | 1011 |
| selfbudget B=8192 qwen3-4b | 3 | 4 | 100% | 3189 | 2427 | 2814 |
| selfbudget B=8192 qwen3-4b | 4 | 4 | 75% | 4081 | 3201 | 3571 |
| selfbudget B=8192 qwen3-4b | 5 | 4 | 100% | 5388 | 5472 | 4764 |
| sc B=256 N=4 qwen3-4b | 1 | 24 | 96% | 7281 | 4599 | 1023 |
| sc B=256 N=4 qwen3-4b | 2 | 24 | 92% | 7139 | 5884 | 1021 |
| sc B=256 N=4 qwen3-4b | 3 | 24 | 92% | 13429 | 9544 | 1023 |
| sc B=256 N=4 qwen3-4b | 4 | 24 | 92% | 16727 | 15446 | 1023 |
| sc B=256 N=4 qwen3-4b | 5 | 24 | 75% | 28267 | 23095 | 1021 |
| sc B=2048 N=4 qwen3-4b | 1 | 24 | 92% | 8459 | 7224 | 5979 |
| sc B=2048 N=4 qwen3-4b | 2 | 24 | 96% | 8511 | 8612 | 6576 |
| sc B=2048 N=4 qwen3-4b | 3 | 24 | 96% | 14025 | 9916 | 7449 |
| sc B=2048 N=4 qwen3-4b | 4 | 24 | 92% | 14774 | 11934 | 7592 |
| sc B=2048 N=4 qwen3-4b | 5 | 24 | 79% | 28569 | 23356 | 8128 |
| sc B=256 N=4 r1-distill-7b | 1 | 24 | 96% | 4369 | 2898 | 1018 |
| sc B=256 N=4 r1-distill-7b | 2 | 24 | 92% | 3215 | 2902 | 978 |
| sc B=256 N=4 r1-distill-7b | 3 | 24 | 96% | 7481 | 3303 | 1014 |
| sc B=256 N=4 r1-distill-7b | 4 | 24 | 88% | 8351 | 6394 | 1023 |
| sc B=256 N=4 r1-distill-7b | 5 | 24 | 88% | 19716 | 14142 | 1023 |
| fixed B=64 qwen3-4b | 1 | 24 | 96% | 2228 | 1352 | 64 |
| fixed B=64 qwen3-4b | 2 | 24 | 96% | 2054 | 1642 | 64 |
| fixed B=64 qwen3-4b | 3 | 24 | 92% | 3783 | 2424 | 64 |
| fixed B=64 qwen3-4b | 4 | 24 | 92% | 4755 | 4252 | 64 |
| fixed B=64 qwen3-4b | 5 | 24 | 75% | 7224 | 7024 | 64 |
| fixed B=96 qwen3-4b | 1 | 24 | 92% | 1972 | 1625 | 96 |
| fixed B=96 qwen3-4b | 2 | 24 | 92% | 2025 | 1952 | 96 |
| fixed B=96 qwen3-4b | 3 | 24 | 92% | 3487 | 2189 | 96 |
| fixed B=96 qwen3-4b | 4 | 24 | 92% | 4216 | 3802 | 96 |
| fixed B=96 qwen3-4b | 5 | 24 | 75% | 7000 | 5256 | 96 |
| fixed B=128 qwen3-4b | 1 | 24 | 92% | 1831 | 1395 | 128 |
| fixed B=128 qwen3-4b | 2 | 24 | 88% | 1976 | 1792 | 128 |
| fixed B=128 qwen3-4b | 3 | 24 | 92% | 3595 | 2822 | 128 |
| fixed B=128 qwen3-4b | 4 | 24 | 92% | 4286 | 4040 | 128 |
| fixed B=128 qwen3-4b | 5 | 24 | 79% | 7022 | 4815 | 128 |
| fixed B=192 qwen3-4b | 1 | 24 | 92% | 1950 | 1390 | 192 |
| fixed B=192 qwen3-4b | 2 | 24 | 96% | 1792 | 1509 | 192 |
| fixed B=192 qwen3-4b | 3 | 24 | 96% | 3515 | 2451 | 192 |
| fixed B=192 qwen3-4b | 4 | 24 | 92% | 4311 | 4099 | 192 |
| fixed B=192 qwen3-4b | 5 | 24 | 83% | 6640 | 5300 | 191 |
| fixed B=256 qwen3-4b | 1 | 24 | 96% | 1848 | 1438 | 256 |
| fixed B=256 qwen3-4b | 2 | 24 | 96% | 1865 | 1586 | 255 |
| fixed B=256 qwen3-4b | 3 | 24 | 96% | 3256 | 1662 | 256 |
| fixed B=256 qwen3-4b | 4 | 24 | 88% | 4947 | 3630 | 256 |
| fixed B=256 qwen3-4b | 5 | 24 | 67% | 7362 | 5560 | 255 |
| fixed B=384 qwen3-4b | 1 | 24 | 96% | 1850 | 935 | 384 |
| fixed B=384 qwen3-4b | 2 | 24 | 96% | 1321 | 688 | 383 |
| fixed B=384 qwen3-4b | 3 | 24 | 83% | 3258 | 2246 | 384 |
| fixed B=384 qwen3-4b | 4 | 24 | 92% | 4032 | 4025 | 383 |
| fixed B=384 qwen3-4b | 5 | 24 | 83% | 6558 | 5108 | 382 |
| fixed B=512 qwen3-4b | 1 | 24 | 96% | 1351 | 840 | 511 |
| fixed B=512 qwen3-4b | 2 | 24 | 92% | 1387 | 836 | 511 |
| fixed B=512 qwen3-4b | 3 | 24 | 96% | 3087 | 2015 | 511 |
| fixed B=512 qwen3-4b | 4 | 24 | 92% | 3885 | 3172 | 511 |
| fixed B=512 qwen3-4b | 5 | 24 | 75% | 5683 | 4396 | 510 |
| fixed B=768 qwen3-4b | 1 | 24 | 92% | 1413 | 1078 | 768 |
| fixed B=768 qwen3-4b | 2 | 24 | 92% | 1362 | 1132 | 767 |
| fixed B=768 qwen3-4b | 3 | 24 | 92% | 3532 | 1682 | 767 |
| fixed B=768 qwen3-4b | 4 | 24 | 88% | 4395 | 3635 | 766 |
| fixed B=768 qwen3-4b | 5 | 24 | 75% | 6317 | 5079 | 766 |
| sysbudget B=-1 qwen3-4b | 1 | 24 | 96% | 4949 | 3227 | 4256 |
| sysbudget B=-1 qwen3-4b | 2 | 24 | 92% | 3616 | 2989 | 2833 |
| sysbudget B=-1 qwen3-4b | 3 | 24 | 96% | 9245 | 4752 | 8138 |
| sysbudget B=-1 qwen3-4b | 4 | 24 | 92% | 9457 | 7263 | 8138 |
| sysbudget B=-1 qwen3-4b | 5 | 24 | 88% | 20136 | 12440 | 18361 |
| fixed B=128 r1-distill-7b | 1 | 24 | 96% | 1118 | 450 | 128 |
| fixed B=128 r1-distill-7b | 2 | 24 | 96% | 688 | 494 | 127 |
| fixed B=128 r1-distill-7b | 3 | 24 | 92% | 2061 | 1074 | 128 |
| fixed B=128 r1-distill-7b | 4 | 24 | 79% | 1929 | 1290 | 128 |
| fixed B=128 r1-distill-7b | 5 | 24 | 83% | 5348 | 3721 | 128 |
| fixed B=256 r1-distill-7b | 1 | 24 | 92% | 1307 | 556 | 253 |
| fixed B=256 r1-distill-7b | 2 | 24 | 100% | 758 | 530 | 241 |
| fixed B=256 r1-distill-7b | 3 | 24 | 96% | 1397 | 737 | 256 |
| fixed B=256 r1-distill-7b | 4 | 24 | 75% | 1879 | 1166 | 256 |
| fixed B=256 r1-distill-7b | 5 | 24 | 75% | 2831 | 1826 | 255 |
| fixed B=512 r1-distill-7b | 1 | 24 | 88% | 1157 | 820 | 483 |
| fixed B=512 r1-distill-7b | 2 | 24 | 96% | 1047 | 948 | 483 |
| fixed B=512 r1-distill-7b | 3 | 24 | 92% | 2378 | 880 | 511 |
| fixed B=512 r1-distill-7b | 4 | 24 | 92% | 1489 | 1290 | 509 |
| fixed B=512 r1-distill-7b | 5 | 24 | 88% | 4878 | 2958 | 511 |
| greedy unbudgeted r1-distill-7b | 1 | 24 | 96% | 2287 | 1766 | 2023 |
| greedy unbudgeted r1-distill-7b | 2 | 24 | 92% | 1981 | 1711 | 1699 |
| greedy unbudgeted r1-distill-7b | 3 | 24 | 96% | 2867 | 1538 | 2500 |
| greedy unbudgeted r1-distill-7b | 4 | 24 | 88% | 3426 | 2558 | 3028 |
| greedy unbudgeted r1-distill-7b | 5 | 24 | 83% | 5895 | 4550 | 5470 |
| sc B=2048 N=4 qwen3-4b | 1 | 6 | 100% | 8722 | 9183 | 7014 |
| sc B=2048 N=4 qwen3-4b | 2 | 6 | 83% | 7006 | 6550 | 5314 |
| sc B=2048 N=4 qwen3-4b | 3 | 6 | 100% | 10849 | 10358 | 7846 |
| sc B=2048 N=4 qwen3-4b | 4 | 6 | 100% | 12116 | 12384 | 7656 |
| sc B=2048 N=4 qwen3-4b | 5 | 6 | 83% | 31341 | 27808 | 8310 |
| sc B=2048 N=4 qwen3-4b | 1 | 12 | 100% | 8474 | 7981 | 6409 |
| sc B=2048 N=4 qwen3-4b | 2 | 12 | 100% | 9459 | 9846 | 7186 |
| sc B=2048 N=4 qwen3-4b | 3 | 12 | 92% | 13172 | 9742 | 7753 |
| sc B=2048 N=4 qwen3-4b | 4 | 12 | 92% | 12131 | 11198 | 7909 |
| sc B=2048 N=4 qwen3-4b | 5 | 12 | 92% | 22998 | 21104 | 8150 |
| fixed B=128 qwq-32b | 1 | 24 | 71% | 1117 | 354 | 130 |
| fixed B=128 qwq-32b | 2 | 24 | 67% | 1340 | 487 | 130 |
| fixed B=128 qwq-32b | 3 | 24 | 83% | 3053 | 2221 | 139 |
| fixed B=128 qwq-32b | 4 | 24 | 79% | 3617 | 3802 | 137 |
| fixed B=128 qwq-32b | 5 | 24 | 71% | 6223 | 5770 | 146 |
| fixed B=256 qwq-32b | 1 | 24 | 75% | 1841 | 1130 | 258 |
| fixed B=256 qwq-32b | 2 | 24 | 54% | 1359 | 415 | 258 |
| fixed B=256 qwq-32b | 3 | 24 | 71% | 2986 | 2486 | 264 |
| fixed B=256 qwq-32b | 4 | 24 | 88% | 4066 | 3536 | 263 |
| fixed B=256 qwq-32b | 5 | 24 | 58% | 6048 | 5752 | 277 |
| fixed B=512 qwq-32b | 1 | 24 | 67% | 2114 | 1639 | 515 |
| fixed B=512 qwq-32b | 2 | 24 | 67% | 1467 | 1040 | 515 |
| fixed B=512 qwq-32b | 3 | 24 | 71% | 2500 | 1792 | 518 |
| fixed B=512 qwq-32b | 4 | 24 | 62% | 3786 | 3979 | 517 |
| fixed B=512 qwq-32b | 5 | 24 | 71% | 5254 | 3860 | 527 |
| fixed B=1024 qwq-32b | 1 | 24 | 62% | 1743 | 1183 | 1018 |
| fixed B=1024 qwq-32b | 2 | 24 | 67% | 1673 | 1231 | 1023 |
| fixed B=1024 qwq-32b | 3 | 24 | 54% | 2257 | 1267 | 1020 |
| fixed B=1024 qwq-32b | 4 | 24 | 62% | 3448 | 1644 | 1010 |
| fixed B=1024 qwq-32b | 5 | 24 | 54% | 5416 | 3900 | 1037 |
| fixed B=2048 qwq-32b | 1 | 24 | 88% | 2369 | 1919 | 1569 |
| fixed B=2048 qwq-32b | 2 | 24 | 75% | 2175 | 2050 | 1781 |
| fixed B=2048 qwq-32b | 3 | 24 | 67% | 2659 | 2050 | 1855 |
| fixed B=2048 qwq-32b | 4 | 24 | 71% | 3365 | 2568 | 1910 |
| fixed B=2048 qwq-32b | 5 | 24 | 67% | 6418 | 4786 | 2057 |
| fixed B=4096 qwq-32b | 1 | 24 | 96% | 2689 | 2048 | 1949 |
| fixed B=4096 qwq-32b | 2 | 24 | 96% | 2464 | 2195 | 2140 |
| fixed B=4096 qwq-32b | 3 | 24 | 92% | 3233 | 2801 | 2488 |
| fixed B=4096 qwq-32b | 4 | 24 | 79% | 4000 | 4098 | 3232 |
| fixed B=4096 qwq-32b | 5 | 24 | 67% | 6027 | 4098 | 3617 |
| greedy unbudgeted qwq-32b | 1 | 24 | 96% | 2480 | 1934 | 2175 |
| greedy unbudgeted qwq-32b | 2 | 24 | 96% | 2355 | 2174 | 2034 |
| greedy unbudgeted qwq-32b | 3 | 24 | 96% | 4024 | 3000 | 3645 |
| greedy unbudgeted qwq-32b | 4 | 24 | 88% | 4876 | 4074 | 4447 |
| greedy unbudgeted qwq-32b | 5 | 24 | 83% | 7987 | 6555 | 7523 |
| fixed B=1536 qwq-32b | 1 | 24 | 71% | 1762 | 1576 | 1438 |
| fixed B=1536 qwq-32b | 2 | 24 | 71% | 1963 | 1569 | 1438 |
| fixed B=1536 qwq-32b | 3 | 24 | 75% | 2817 | 1634 | 1436 |
| fixed B=1536 qwq-32b | 4 | 24 | 75% | 3602 | 2094 | 1491 |
| fixed B=1536 qwq-32b | 5 | 21 | 67% | 5090 | 3285 | 1544 |
| fixed B=768 qwq-32b | 1 | 24 | 71% | 1562 | 1026 | 770 |
| fixed B=768 qwq-32b | 2 | 24 | 67% | 1397 | 1083 | 770 |
| fixed B=768 qwq-32b | 3 | 24 | 71% | 2849 | 1718 | 776 |
| fixed B=768 qwq-32b | 4 | 24 | 62% | 3074 | 2116 | 773 |
| fixed B=768 qwq-32b | 5 | 24 | 67% | 6097 | 4357 | 797 |
| fixed B=128 r1-distill-7b | 1 | 24 | 92% | 1110 | 468 | 128 |
| fixed B=128 r1-distill-7b | 2 | 24 | 96% | 628 | 416 | 128 |
| fixed B=128 r1-distill-7b | 3 | 24 | 96% | 2251 | 1054 | 128 |
| fixed B=128 r1-distill-7b | 4 | 24 | 75% | 2685 | 1454 | 128 |
| fixed B=128 r1-distill-7b | 5 | 24 | 75% | 4704 | 2179 | 128 |
| fixed B=256 r1-distill-7b | 1 | 24 | 88% | 1078 | 560 | 246 |
| fixed B=256 r1-distill-7b | 2 | 24 | 92% | 715 | 574 | 241 |
| fixed B=256 r1-distill-7b | 3 | 24 | 88% | 1664 | 634 | 255 |
| fixed B=256 r1-distill-7b | 4 | 24 | 88% | 2143 | 1114 | 256 |
| fixed B=256 r1-distill-7b | 5 | 24 | 71% | 4422 | 1860 | 256 |
| fixed B=512 r1-distill-7b | 1 | 24 | 96% | 1228 | 766 | 478 |
| fixed B=512 r1-distill-7b | 2 | 24 | 100% | 938 | 716 | 441 |
| fixed B=512 r1-distill-7b | 3 | 24 | 88% | 2757 | 1280 | 503 |
| fixed B=512 r1-distill-7b | 4 | 24 | 79% | 2850 | 1716 | 511 |
| fixed B=512 r1-distill-7b | 5 | 24 | 83% | 4429 | 2166 | 511 |
| greedy unbudgeted r1-distill-7b | 1 | 24 | 100% | 1952 | 1498 | 1683 |
| greedy unbudgeted r1-distill-7b | 2 | 24 | 96% | 1864 | 1788 | 1593 |
| greedy unbudgeted r1-distill-7b | 3 | 24 | 92% | 3416 | 1948 | 3072 |
| greedy unbudgeted r1-distill-7b | 4 | 24 | 83% | 3005 | 2342 | 2633 |
| greedy unbudgeted r1-distill-7b | 5 | 24 | 83% | 6525 | 5246 | 6086 |
| fixed B=256 r1-distill-7b | 1 | 24 | 96% | 1122 | 500 | 254 |
| fixed B=256 r1-distill-7b | 2 | 24 | 92% | 630 | 511 | 244 |
| fixed B=256 r1-distill-7b | 3 | 24 | 92% | 1248 | 648 | 248 |
| fixed B=256 r1-distill-7b | 4 | 24 | 79% | 2011 | 1342 | 256 |
| fixed B=256 r1-distill-7b | 5 | 24 | 75% | 4623 | 1970 | 256 |
| fixed B=256 r1-distill-7b | 1 | 24 | 100% | 1130 | 572 | 244 |
| fixed B=256 r1-distill-7b | 2 | 24 | 92% | 929 | 564 | 241 |
| fixed B=256 r1-distill-7b | 3 | 24 | 88% | 1661 | 714 | 248 |
| fixed B=256 r1-distill-7b | 4 | 24 | 83% | 1701 | 1174 | 256 |
| fixed B=256 r1-distill-7b | 5 | 24 | 83% | 4641 | 2334 | 255 |
