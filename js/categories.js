// Friendly Arabic names for internal category codes shown to the user.
window.categoryLabelAr = function (code) {
    const map = { complaint: "شكوى", inspection: "فحص", report: "تقرير", memo: "مذكرة", stats: "إحصائية", promotion: "ترقية", correspondence: "مكاتبة" };
    return map[String(code || "").toLowerCase()] || code || "";
};
