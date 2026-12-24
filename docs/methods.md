# Methods and decisions

Why each step works the way it does, and what it cannot tell you.

**Where did the data come from?**
I generated it. No real wholesaler publishes invoice-level data, so I simulated customers who order on their own rhythm, prices that change, promotions, returns and a CRM pipeline. See `generate.py`.

**If you made the data, what do the findings prove?**
Only that the method works. I know the right answers because I built them in, so I can check whether the analysis recovers them. Real data would be messier.

**How do you handle duplicates?**
Each invoice line has a unique number. If it appears more than once I keep the version in the latest file, because that holds any correction. I count exact repeats and corrections separately.

**Why not fill missing values with the average?**
An average invents a number. Most gaps can be solved exactly: a missing discount follows from quantity, price and invoice total. If a value cannot be recovered, the row is set aside.

**What counts as an unusual transaction?**
Five rules: a quantity far above that customer's normal, a price or cost more than 25% away from the price list, a discount more than 8 points above what was agreed, and large credits. "Normal" uses the median, because an average is dragged up by the very errors I am looking for.

**Why did profit grow less than revenue?**
Use the bridge in `sql/10_executive.sql`. Work out what profit would have been if only volume changed, then add mix, list price, discount and cost one at a time. The effects add up exactly to the change in profit.

**Prices rose by as much as costs in pounds. Why did margin fall?**
If a £10 product costs £8 and both rise by £1, profit is still £2 but margin falls from 20% to 18.2%. Protecting the margin percentage needs a price rise of the same *percentage*.

**How do you know a promotion lost money?**
Compare sales in the promotion with the four weeks before, adjusted for how other categories moved. That gives the extra volume. Then compare total profit with what we would have made at normal prices. The method is called difference-in-differences. It misses customers stocking up early and sales taken from other products.

**What is the break-even volume for a discount?**
At a 20% margin, a 10% discount halves the profit per case, so you must sell twice as many. That is a 100% rise just to stand still. The formula is discount ÷ (margin − discount).

**Why is the drinks promotion worse than the hygiene one with a similar discount?**
Drinks start with a thin margin, so the discount removes most of the profit. Hygiene products start near 40%.

**How did you choose the forecast?**
I tested five methods from several starting points in the past, always predicting 12 weeks the method had not seen, and picked the lowest error. Then I scored it once on the final 12 weeks. The error was higher on the final test than in the earlier ones. That is common, and it is why the final test matters.

**Why SQL and pandas together?**
Pandas is easier for messy text files and row-by-row repairs. SQL is easier to read and check for business definitions, and Tableau, Excel and the report all use the same result tables.

**What would you do next with real data?**
Agree the metric definitions with finance first. Then add delivery cost for each customer, and trial the price rises in one region before rolling them out.
