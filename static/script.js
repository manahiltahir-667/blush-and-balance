
document.addEventListener("DOMContentLoaded", () => {
    const $ = (id) => document.getElementById(id);

    const expenseForm = $("expense-form");
    const budgetForm = $("budget-form");

    const today = new Date();
    const currentDate = [
        today.getFullYear(),
        String(today.getMonth() + 1).padStart(2, "0"),
        String(today.getDate()).padStart(2, "0")
    ].join("-");

    const currentMonth = currentDate.slice(0, 7);

    // Set default dates and months.
    $("date").value = currentDate;
    $("month-filter").value = currentMonth;
    $("budget-month").value = currentMonth;
    $("category-month-filter").value = currentMonth;
    $("history-month-filter").value = currentMonth;

    // Format amounts in Pakistani rupees.
    function formatMoney(amount) {
        return "Rs. " + Number(amount || 0).toLocaleString("en-PK", {
            minimumFractionDigits: 2,
            maximumFractionDigits: 2
        });
    }

    // Make requests to the Flask backend.
    async function apiRequest(url, options = {}) {
        const response = await fetch(url, {
            ...options,
            headers: {
                "Content-Type": "application/json",
                ...options.headers
            }
        });

        const data = await response.json();

        if (!response.ok || !data.success) {
            throw new Error(data.error || "Something went wrong.");
        }

        return data;
    }

    function showError(error) {
        alert(error.message || "Something went wrong. Please try again.");
    }

    // Load the monthly financial summary.
    async function loadSummary() {
        const month = $("month-filter").value || currentMonth;

        try {
            const data = await apiRequest(
                `/api/summary?month=${encodeURIComponent(month)}`
            );

            $("total-expenses").textContent =
                formatMoney(data.total_expenses);

            $("monthly-budget").textContent =
                data.budget_set ? formatMoney(data.budget) : "Not set";

            $("remaining-budget").textContent =
                data.budget_set
                    ? formatMoney(data.remaining_budget)
                    : "Not set";

            const percentage = Number(data.percent_used || 0);

            $("budget-percentage").textContent =
                `${percentage.toFixed(1)}% used`;

            $("budget-progress-bar").style.width =
                `${Math.min(Math.max(percentage, 0), 100)}%`;

            if (!data.budget_set) {
                $("budget-message").textContent =
                    "Set a monthly budget to start tracking your progress. ♡";
            } else if (data.over_budget) {
                $("budget-message").textContent =
                    "You've gone over your budget. Time for a little spending check-in.";
            } else if (percentage >= 80) {
                $("budget-message").textContent =
                    "You're getting close to your budget limit. Spend thoughtfully. ♡";
            } else {
                $("budget-message").textContent =
                    "You're keeping track of your spending. Keep it up! ✿";
            }
        } catch (error) {
            showError(error);
        }
    }

    // Display the category spending breakdown.
    async function loadCategories() {
        const month = $("category-month-filter").value || currentMonth;

        try {
            const data = await apiRequest(
                `/api/summary?month=${encodeURIComponent(month)}`
            );

            const container = $("category-breakdown");
            container.replaceChildren();

            const totals = data.category_totals || [];

            const categories = Array.isArray(totals)
                ? totals
                : Object.entries(totals).map(([category, total]) => ({
                    category,
                    total
                }));

            if (categories.length === 0) {
                container.innerHTML = `
                    <div class="empty-state">
                        <span>✿</span>
                        <p>Your spending story will appear here.</p>
                        <small>Add your first expense to get started.</small>
                    </div>
                `;
                return;
            }

            const largestAmount = Math.max(
                ...categories.map(item => Number(item.total || 0)),
                1
            );

            categories.forEach(item => {
                const categoryName = item.category;
                const amount = Number(item.total || 0);
                const percentage = (amount / largestAmount) * 100;

                const row = document.createElement("div");
                row.className = "category-row";

                const info = document.createElement("div");
                info.className = "category-info";

                const name = document.createElement("span");
                name.className = "category-name";
                name.textContent = categoryName;

                const value = document.createElement("span");
                value.className = "category-amount";
                value.textContent = formatMoney(amount);

                info.append(name, value);

                const track = document.createElement("div");
                track.className = "category-bar-track";

                const fill = document.createElement("div");
                fill.className = "category-bar-fill";
                fill.style.width = `${percentage}%`;

                track.appendChild(fill);
                row.append(info, track);
                container.appendChild(row);
            });
        } catch (error) {
            showError(error);
        }
    }

    // Load and display expense transactions.
    async function loadExpenses() {
        const month = $("history-month-filter").value;
        const category = $("history-category-filter").value;

        const params = new URLSearchParams();

        if (month) params.set("month", month);
        if (category) params.set("category", category);

        try {
            const data = await apiRequest(
                `/api/expenses?${params.toString()}`
            );

            const tbody = $("expense-list");
            tbody.replaceChildren();

            const expenses = data.expenses || [];

            if (expenses.length === 0) {
                const row = document.createElement("tr");
                const cell = document.createElement("td");

                cell.colSpan = 5;
                cell.className = "empty-table-message";
                cell.textContent = "♡ No expenses just yet.";

                row.appendChild(cell);
                tbody.appendChild(row);
            } else {
                expenses.forEach(expense => {
                    const row = document.createElement("tr");

                    const titleCell = document.createElement("td");
                    titleCell.textContent = expense.title;

                    const categoryCell = document.createElement("td");
                    categoryCell.textContent = expense.category;

                    const dateCell = document.createElement("td");
                    dateCell.textContent = expense.date;

                    const amountCell = document.createElement("td");
                    amountCell.textContent = formatMoney(expense.amount);

                    const actionsCell = document.createElement("td");

                    const editButton = document.createElement("button");
                    editButton.type = "button";
                    editButton.textContent = "Edit";
                    editButton.className = "action-button";
                    editButton.addEventListener("click", () => {
                        editExpense(expense);
                    });

                    const deleteButton = document.createElement("button");
                    deleteButton.type = "button";
                    deleteButton.textContent = "Delete";
                    deleteButton.className = "action-button delete-button";
                    deleteButton.addEventListener("click", () => {
                        deleteExpense(expense.id);
                    });

                    actionsCell.append(editButton, deleteButton);

                    row.append(
                        titleCell,
                        categoryCell,
                        dateCell,
                        amountCell,
                        actionsCell
                    );

                    tbody.appendChild(row);
                });
            }

            $("expense-count").textContent =
                `${expenses.length} transaction${expenses.length === 1 ? "" : "s"}`;

        } catch (error) {
            showError(error);
        }
    }

    // Refresh the dashboard after changes.
    async function refreshDashboard() {
        await Promise.all([
            loadSummary(),
            loadCategories(),
            loadExpenses()
        ]);
    }

    // Add or update an expense.
    expenseForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const expenseId = $("expense-id").value;

        const expense = {
            title: $("title").value.trim(),
            amount: Number($("amount").value),
            category: $("category").value,
            date: $("date").value,
            note: $("note").value.trim()
        };

        if (!expense.title || !expense.category || !expense.date ||
            !Number.isFinite(expense.amount) || expense.amount <= 0) {
            alert("Please fill in all required fields correctly.");
            return;
        }

        const url = expenseId
            ? `/api/expenses/${expenseId}`
            : "/api/expenses";

        const method = expenseId ? "PUT" : "POST";

        try {
            const data = await apiRequest(url, {
                method,
                body: JSON.stringify(expense)
            });

            alert(data.message || "Expense saved successfully! ♡");

            expenseForm.reset();
            $("expense-id").value = "";
            $("date").value = currentDate;

            $("submit-expense").innerHTML =
                "<span>＋</span> Save expense";

            await refreshDashboard();

        } catch (error) {
            showError(error);
        }
    });

    // Fill the form when editing an expense.
    function editExpense(expense) {
        $("expense-id").value = expense.id;
        $("title").value = expense.title;
        $("amount").value = expense.amount;
        $("category").value = expense.category;
        $("date").value = expense.date;
        $("note").value = expense.note || "";

        $("submit-expense").textContent = "Update expense";

        $("add-expense").scrollIntoView({
            behavior: "smooth",
            block: "start"
        });
    }

    // Delete an expense.
    async function deleteExpense(id) {
        const confirmed = confirm(
            "Are you sure you want to delete this expense?"
        );

        if (!confirmed) return;

        try {
            const data = await apiRequest(`/api/expenses/${id}`, {
                method: "DELETE"
            });

            alert(data.message || "Expense deleted.");

            await refreshDashboard();

        } catch (error) {
            showError(error);
        }
    }

    // Save a monthly budget.
    budgetForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const month = $("budget-month").value;
        const amount = Number($("budget-amount").value);

        if (!month || !Number.isFinite(amount) || amount <= 0) {
            alert("Please enter a valid month and budget amount.");
            return;
        }

        try {
            const data = await apiRequest("/api/budget", {
                method: "POST",
                body: JSON.stringify({ month, amount })
            });

            alert(data.message || "Your budget has been saved! ♡");

            $("month-filter").value = month;
            $("category-month-filter").value = month;

            await refreshDashboard();

        } catch (error) {
            showError(error);
        }
    });

    // Update the dashboard when filters change.
    $("month-filter").addEventListener("change", loadSummary);

    $("category-month-filter").addEventListener(
        "change",
        loadCategories
    );

    $("history-month-filter").addEventListener(
        "change",
        loadExpenses
    );

    $("history-category-filter").addEventListener(
        "change",
        loadExpenses
    );

    // Load everything when the page opens.
    refreshDashboard();
});
