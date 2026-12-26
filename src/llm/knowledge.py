"""Small built-in study knowledge base used by demo mode (no external AI needed)."""
from __future__ import annotations

TOPICS: list[tuple[list[str], str, str]] = [
    (["mean", "median", "mode", "average"], "Mean, median and mode",
     "Mean = sum / count. Median = middle value after sorting (robust to outliers). Mode = most frequent value. "
     "Example: for 2, 3, 3, 4, 18 the mean is 6, the median is 3 and the mode is 3 - the outlier 18 pulls the mean up but not the median."),
    (["variance", "standard deviation", "std"], "Variance and standard deviation",
     "Variance is the average squared distance from the mean; standard deviation is its square root, in the original units. "
     "Small values mean data is tightly clustered, large values mean it is spread out. Use n-1 in the denominator for a sample."),
    (["probability", "bayes", "conditional"], "Probability and Bayes' theorem",
     "Probability is a number from 0 to 1. P(A|B) = P(A and B) / P(B). Bayes: P(A|B) = P(B|A) P(A) / P(B). "
     "Tip: write a small table of counts first, then read off the fractions."),
    (["normal distribution", "gaussian", "bell curve"], "Normal distribution",
     "A symmetric bell curve described by mean and standard deviation. About 68% of values lie within 1 SD, 95% within 2 SD and 99.7% within 3 SD. "
     "A z-score = (x - mean) / SD tells you how many SDs a value is from the mean."),
    (["hypothesis", "p-value", "p value", "significance"], "Hypothesis testing and p-values",
     "State a null hypothesis (no effect), collect data, and compute how surprising the data would be if the null were true - that is the p-value. "
     "A small p-value (commonly below 0.05) is evidence against the null; it is not the probability the null is true."),
    (["correlation"], "Correlation",
     "Pearson correlation r ranges from -1 to 1 and measures linear association. Correlation does not prove causation; "
     "always plot the data (a scatter plot) before trusting r."),
    (["regression", "least squares"], "Linear regression",
     "Fits a line y = a + b x by minimising the sum of squared errors. The slope b is the expected change in y per unit change in x. "
     "Check R-squared, residual plots and whether the relationship really looks linear."),
    (["overfitting", "underfitting", "bias", "variance tradeoff"], "Overfitting vs underfitting",
     "Overfitting: the model memorises noise (great on training data, poor on new data). Underfitting: too simple to capture the pattern. "
     "Use train/test splits, cross-validation, simpler models or regularisation."),
    (["supervised", "unsupervised", "clustering", "k-means", "kmeans"], "Supervised vs unsupervised learning",
     "Supervised learning uses labelled examples (predict marks, classify risk). Unsupervised learning finds structure without labels, "
     "e.g. K-Means groups similar students by repeatedly assigning points to the nearest centre and moving the centres."),
    (["join", "inner join", "left join"], "SQL joins",
     "INNER JOIN keeps rows with a match in both tables. LEFT JOIN keeps every left-table row and fills NULL where there is no match. "
     "Example: SELECT s.name, r.total FROM students s JOIN results r ON r.student_id = s.id;"),
    (["normalization", "normalisation", "1nf", "2nf", "3nf"], "Database normalisation",
     "1NF: atomic values, no repeating groups. 2NF: no partial dependency on part of a composite key. 3NF: no transitive dependency "
     "(non-key attributes depend only on the key). It reduces duplication and update anomalies."),
    (["primary key", "foreign key", "constraint"], "Keys and constraints",
     "A primary key uniquely identifies a row. A foreign key references another table's key and keeps data consistent. "
     "Constraints (NOT NULL, UNIQUE, CHECK) make the database reject bad data."),
    (["transaction", "acid"], "Transactions and ACID",
     "A transaction is a group of operations that succeed or fail together. ACID = Atomicity, Consistency, Isolation, Durability."),
    (["list comprehension", "comprehension"], "Python list comprehensions",
     "[x*x for x in range(5) if x % 2 == 0] builds a list in one line: expression, loop, optional condition. Prefer them for simple transformations."),
    (["dictionary", "dict", "list vs", "tuple"], "Python lists, tuples and dictionaries",
     "list = ordered, changeable; tuple = ordered, fixed; dict = key to value lookups (fast by key); set = unique items. "
     "Choose by how you will access and change the data."),
    (["recursion", "recursive"], "Recursion",
     "A function that calls itself on a smaller problem until a base case stops it. Always write the base case first, e.g. factorial(0) = 1."),
    (["big o", "complexity", "time complexity"], "Time complexity (Big-O)",
     "Describes how running time grows with input size n: O(1) constant, O(log n) binary search, O(n) one pass, O(n log n) good sorting, O(n^2) nested loops."),
    (["osi", "tcp", "ip address", "networking", "subnet"], "Networking basics (OSI / TCP-IP)",
     "OSI has 7 layers (physical, data link, network, transport, session, presentation, application). TCP is reliable and connection-oriented; UDP is faster "
     "but unreliable. IP addresses locate hosts; subnet masks split the network and host parts."),
    (["derivative", "differentiation", "calculus"], "Derivatives",
     "A derivative is the instantaneous rate of change (slope of the tangent). Power rule: d/dx x^n = n x^(n-1). Product rule: (uv)' = u'v + uv'. "
     "Chain rule: d/dx f(g(x)) = f'(g(x)) g'(x)."),
    (["integral", "integration"], "Integration",
     "Integration reverses differentiation and measures area under a curve. Power rule: integral x^n dx = x^(n+1)/(n+1) + C (n != -1). "
     "Definite integrals use F(b) - F(a)."),
    (["matrix", "eigen", "linear algebra", "determinant"], "Matrices and eigenvalues",
     "A matrix represents a linear transformation. An eigenvector keeps its direction under the transformation; the eigenvalue is how much it is stretched: A v = lambda v. "
     "Solve det(A - lambda I) = 0 for the eigenvalues."),
]


def lookup(question: str) -> tuple[str, str] | None:
    q = question.lower()
    best, best_len = None, 0
    for keys, title, text in TOPICS:
        for k in keys:
            if k in q and len(k) > best_len:
                best, best_len = (title, text), len(k)
    return best
