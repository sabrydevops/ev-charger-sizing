# How many EV chargers should a public site install?

**[Watch the demo video](https://youtu.be/gDE2nCkF3-w)** · **[Try the live calculator](https://sabrydevops.github.io/ev-charger-sizing/)** · **[العربية](#arabic)**

**Answer for our example site (80 cars a day): 6 chargers cost least if the inputs are right. We recommend 7, because the inputs are uncertain and building too few costs far more than building one too many.**

Too few chargers wastes drivers' time. Too many wastes money. This project puts both in dollars per day, finds the balance, and tests how far the answer can be trusted.

## 1. The model

Choose the whole number of chargers `c` that minimises

```
C(c) = F·c + w·W(c)      [$/day]
```

| Symbol | Meaning | Base value | Basis |
|---|---|---|---|
| Λ | cars arriving per day | 80 | Assumed: a busy site |
| λ(t) | arrival rate by hour (cars/h) | early-evening peak of 7.1 | Assumed daily shape |
| s = 1/μ | mean session length | 32 min | Assumed: faster than the 42 min average for paid sessions in 2020–23 [1], as chargers and cars improve; 42 min is tested in section 4 |
| w | value of a driver's waiting hour | $27.15 | Delaware DOT, 2026 car value of time [2] |
| | installed cost per charger | $100,000 | Assumed; varied from $50k to $200k |
| | upkeep per charger | $3,000/year | Assumed |
| | lifetime and discount rate | 10 years, 5% | Assumed |

**Charger cost.** Spreading the installed cost over its life with the annuity factor `r / (1 − (1+r)^−n)` and adding upkeep gives **F = $43.70 per charger per day**.

**Waiting.** Cars arrive at random (Poisson) at a rate that changes by hour, wait in one line, and take exponentially distributed sessions. This is an M(t)/M/c queue. If `Pₙ(t)` is the probability that `n` cars are on site:

```
dPₙ/dt = λ(t)·Pₙ₋₁ + min(n+1, c)·μ·Pₙ₊₁ − (λ(t) + min(n, c)·μ)·Pₙ
W(c)   = ∫₀²⁴ Σₙ max(n − c, 0)·Pₙ(t) dt      [driver-hours/day]
```

We integrate this until each day repeats the one before. The integral counts every hour spent by every waiting car, so it is total waiting time.

**Decision rule.** In our results, each added charger saves less waiting than the one before. So keep adding chargers while the next one's saving is worth more than it costs:

```
w · [W(c) − W(c+1)]  >  F
```

## 2. Result

| Chargers | Mean wait | Cars that wait | Total cost/day |
|---|---|---|---|
| 4 | 12.3 min | 40% | $621 |
| 5 | 3.5 min | 20% | $345 |
| **6** | **1.1 min** | **9%** | **$301** |
| 7 | 0.3 min | 4% | $318 |
| 8 | 0.1 min | 1% | $353 |

![Cost by number of chargers](figures/1_cost.png)

The curve is lopsided. One charger too many costs $17 a day; one too few costs $45, and two too few costs $321.

Six stays the cheapest choice for any value of waiting time between **$13.43 and $44.59 per hour**.

### Why simple rules fail

| Sizing rule | Chargers | Extra cost per year vs 6 |
|---|---|---|
| Average load (1.78 busy chargers), rounded up | 2 | Unworkable: average waits of nearly 4 hours |
| Standard queue formula at the average arrival rate | 5 | $16,300 |
| Standard queue formula at the peak rate all day | 7 | $6,200 |

Queues form in the evening peak, which a daily average hides.

![Queue by hour](figures/2_queue_by_hour.png)

## 3. Validation

1. **Known cases.** The Erlang C code matches textbook M/M/1 and M/M/2 answers.
2. **Exact formula.** With flat demand, our solver matches Erlang C to within 0.00003%.
3. **Independent simulation.** A separate car-by-car simulation of 4,000 days uses none of the solver's equations. For 4 to 8 chargers, the solver's result falls inside the simulation's 95% confidence interval every time.
4. **A different session-length assumption.** Real sessions probably vary less than the exponential distribution implies. With lognormal sessions (standard deviation half the mean), waiting falls by 17–27% but **6 chargers is still cheapest**.

![Validation](figures/3_validation.png)

## 4. Sensitivity: how the answer changes

| Changing one input | Best number of chargers (low / high) |
|---|---|
| Demand: 40 / 120 cars a day | 4 / 8 |
| Session length: 20 / 45 min | 4 / 8 |
| Value of waiting: $10 / $55 per hour | 5 / 7 |
| Daily pattern: flat / sharper peak | 5 / 7 |
| Installed cost: $50k / $200k | 7 / 6 |

Demand and session length matter most. At the 42-minute average the US Department of Energy reported for 2020–23 [1], the best number is already 7 ($368 a day, against $437 for 6). Doubling the installed cost does not change the answer. **Before building, a site should spend its effort on forecasting demand, not on refining cost quotes.**

![Decision map](figures/4_decision_map.png)

### When every input is uncertain

We drew 5,000 random scenarios: 50–120 cars a day, 24–42 minute sessions, $15–55 per hour of waiting, and $60k–180k per charger, each uniform and independent. *Regret* is the extra daily cost compared with the best choice for that scenario.

| Chargers | Best in | Average regret/day | 95th-percentile regret/day |
|---|---|---|---|
| 5 | 21% | $428 | $2,089 |
| 6 | **24%** | $129 | $683 |
| **7** | 23% | **$57** | $192 |
| 8 | 15% | $63 | **$172** |
| 9 | 8% | $97 | $231 |

Six is the most frequent winner, but it loses badly when demand turns out high. Seven has the lowest average regret.

## 5. Recommendation

- **Uncertain forecast, or sessions nearer 42 minutes: install 7.** It costs $17 a day more than 6 in the base case and cuts average regret by more than half.
- **Well-measured demand close to 80 a day, with sessions near 32 minutes: install 6.**
- **Very cautious planner:** 8 is close behind 7 on average and slightly better in bad scenarios.

## 6. Limitations

- Demand, its daily pattern, session length and charger costs are illustrative, not measurements from a real site. Replace them before using the answer.
- Drivers never give up and leave. This overstates waiting at crowded sites, so the very high costs for too few chargers, and the advantage of 7 over 6, are probably overstated too. Lost customers are not counted.
- More chargers do not attract more drivers, every day has the same pattern, and chargers never break down. Weekends, holidays and faults would favour more chargers.
- Electricity prices, grid connection limits and charging revenue are left out.
- The uncertainty ranges are our judgement. Different ranges would change the regret figures. Waiting times there are interpolated from a grid, with errors of up to 6% in 120 spot checks.

## 7. Reproduce

```
pip install -r requirements.txt
python ev_chargers.py
```

This takes a few minutes. It runs the known-case checks, then writes the results to `results.json` and the charts to `figures/`. The random seed is fixed. Inputs are at the top of `ev_chargers.py`. For the 42-minute case, set `SERVICE = 42 / 60`.

## Sources

1. US Department of Energy, [Fact of the Week #1319](https://www.energy.gov/node/4835693)
2. Delaware DOT, [Road User Cost Values for 2022 to 2026](https://deldot.gov/Publications/manuals/dgm/pdfs/1-24_Road%20User%20Cost%20Values%20for%202022%20to%202026.pdf)

Built with AI assistance (Claude) for the model, code and write-up.

---

<a id="arabic"></a>
<div dir="rtl" lang="ar">

## ملخص بالعربية: كم شاحنًا للسيارات الكهربائية يحتاج موقع عام؟

**[جرّب الحاسبة بالعربية](https://sabrydevops.github.io/ev-charger-sizing/#ar)** · **[شاهد الفيديو (بالإنجليزية)](https://youtu.be/gDE2nCkF3-w)**

**في موقعنا النموذجي (80 سيارة يوميًا)، ستة شواحن هي الأقل تكلفة إذا كانت المدخلات صحيحة. لكننا نوصي بسبعة، لأن المدخلات غير مؤكدة، وتركيب عدد أقل من اللازم يكلّف أكثر بكثير من زيادة شاحن واحد.**

### النموذج

نختار عدد الشواحن الذي يحقق أقل تكلفة يومية: تكلفة الشواحن مضافًا إليها قيمة الوقت الذي يقضيه السائقون في الانتظار. تصل السيارات عشوائيًا بمعدل يتغير على مدار اليوم ويبلغ ذروته أول المساء. والقاعدة بسيطة: أضف شاحنًا آخر ما دامت قيمة الانتظار الذي يوفّره أكبر من تكلفته.

### النتائج

| عدد الشواحن | متوسط الانتظار (دقيقة) | التكلفة اليومية (دولار) | متوسط التكلفة الإضافية يوميًا عند عدم اليقين (دولار) |
|---|---|---|---|
| 5 | 3.5 | 345 | 428 |
| **6** | 1.1 | **301 (الأقل)** | 129 |
| **7** | 0.3 | 318 | **57 (الأقل)** |
| 8 | 0.1 | 353 | 63 |

التخطيط على أساس متوسط الطلب يعطي شاحنين فقط، مع انتظار يقارب أربع ساعات.

### كيف اختبرنا النموذج

- عند ثبات الطلب، تتطابق النتائج مع صيغة Erlang C الدقيقة بفارق لا يتجاوز 0.00003%.
- تتفق محاكاة مستقلة على مدى 4,000 يوم مع النموذج ضمن فترة ثقة 95%، في الأحجام الخمسة التي اختبرناها.
- الطلب ومدة الشحن هما الأكثر تأثيرًا: كل منهما ينقل العدد الأفضل بين أربعة وثمانية.

### حدود النموذج

الطلب ونمطه اليومي ومدة الشحن وتكلفة الشواحن أرقام توضيحية، وليست بيانات من موقع حقيقي. ولا يغادر السائقون الطابور في النموذج، ما يبالغ على الأرجح في تكلفة تركيب عدد أقل من اللازم.

أُعدّ النموذج والكود والنص بمساعدة الذكاء الاصطناعي (Claude). التفاصيل الكاملة والمصادر في النص الإنجليزي أعلاه.

</div>
