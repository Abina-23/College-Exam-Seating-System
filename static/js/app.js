document.addEventListener("DOMContentLoaded", () => {
  const toggle = document.getElementById("menuToggle");
  const sidebar = document.getElementById("sidebar");
  if (toggle && sidebar) toggle.addEventListener("click", () => sidebar.classList.toggle("open"));

  const selectAll = document.getElementById("selectAllStudents");
  if (selectAll) {
    selectAll.addEventListener("click", () => {
      const boxes = [...document.querySelectorAll('input[name="student_ids"]')];
      const allChecked = boxes.length && boxes.every(box => box.checked);
      boxes.forEach(box => box.checked = !allChecked);
      selectAll.textContent = allChecked ? "Select all" : "Clear selection";
    });
  }

  document.querySelectorAll(".flash").forEach(el => {
    window.setTimeout(() => {
      if (el.isConnected) el.classList.add("fade-out");
      window.setTimeout(() => el.remove(), 350);
    }, 5500);
  });
});
