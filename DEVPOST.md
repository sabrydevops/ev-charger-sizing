# Title
Seven Chargers, Not Six: Sizing EV Charging Sites Under Uncertainty

# Tagline
A tested queueing model that balances charger cost against drivers' waiting time, and shows why the cheapest plan on paper is not the safest one.

# Inspiration
A charging site with too few chargers wastes drivers' time. One with too many wastes money. Planning for average demand sounds sensible, but drivers don't arrive evenly through the day. We wanted to know how many chargers a site should build, and how sure we could be.

# What it does
The model finds the number of chargers with the lowest total daily cost: chargers plus the value of time drivers spend waiting.

For an example site with 80 cars a day:
- **6 chargers cost least** if every input is right: $301 a day, with an average wait of about 1 minute.
- **Sizing for average demand gives 2 chargers**, and waits of nearly 4 hours.
- **We recommend 7 when the forecast is uncertain.** Across 5,000 scenarios, 7 had the lowest average penalty for being wrong: $57 a day, against $129 for 6.

# How we built it
We modelled the site as a queue with random arrivals that peak in the early evening (an M(t)/M/c queue). We solved its probability equations numerically in Python and added the annualised cost of each charger. The decision rule is simple: add another charger while the waiting time it saves is worth more than its cost.

# How we tested it
- **Exact formula:** with steady demand, the solver matches the Erlang C formula to within 0.00003%.
- **Independent simulation:** a separate car-by-car simulation of 4,000 days agrees within its 95% confidence interval at all five sizes tested.
- **Different assumption:** with less variable charging sessions, 6 is still cheapest.
- **Sensitivity:** changing demand or session length moves the answer between 4 and 8 chargers. Doubling the installed cost leaves it at 6. With the 42-minute average session the US Department of Energy reported for 2020–23, instead of our assumed 32, the answer becomes 7.

# Challenges we ran into
Standard queue formulas assume steady demand. Using them at the average rate gives 5 chargers, and at the peak rate gives 7. Neither matches the best answer of 6, so we had to model the whole day.

# Accomplishments that we're proud of
The model doesn't stop at one "optimal" number. It shows when that number changes, and that building too few costs far more than building one too many.

# What we learned
The most likely best answer and the safest decision can differ. We also found that a better demand forecast is worth more than a more precise cost quote.

# Limitations
Demand, its daily pattern, session length and charger costs are illustrative, not data from a real site. Drivers in the model never give up and leave, which probably overstates the cost of building too few.

# What's next
Use arrival data from a real site, let drivers leave long queues, and add charger breakdowns and electricity prices.

# Built with
Python, NumPy, Matplotlib

# AI disclosure
Claude (Anthropic) helped develop the model, code and write-up.
