# Power Query guide

These scripts rebuild the Python cleaning rules inside Excel. They are a second, independent route to the same totals. They were written for Excel on Windows and have been syntax-checked, but not yet run in Excel. On a Mac, Microsoft lists blank queries and folder refresh as [supported for Microsoft 365 subscribers](https://support.microsoft.com/en-us/excel/power-query-data-sources-in-excel-versions), so start from **Get Data > Blank Query** there and use a path such as `/Users/you/uk-wholesale-analytics`.

1. In Excel, choose **Data > Get Data > From Other Sources > Blank Query**, then open **Advanced Editor**.
2. Paste one file from `power_query/`, in number order.
3. Rename the query to the name on the first line of the file, such as `ProjectFolder`.
4. In `ProjectFolder`, change the path to where you saved this project.
5. Repeat for all five. If Excel asks about privacy levels, choose the same level for every source.
6. Load `Reconciliation`. It compares row count, revenue and gross profit with the Python totals in `data/processed/control_totals.csv`.
