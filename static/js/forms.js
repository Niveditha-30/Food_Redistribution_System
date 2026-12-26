
document.addEventListener("DOMContentLoaded", function () {

    const nameLabel = document.getElementById("nameLabel");
    const nameInput = document.getElementById("name");

    document.querySelectorAll('input[name="role"]').forEach(function (radio) {
        radio.addEventListener("change", function () {

            if (this.value === "ngo") {
                nameLabel.textContent = "NGO / Organization name";
                nameInput.placeholder = "Enter organization name";
            } else if (this.value === "donor") {
                nameLabel.textContent = "Donor / Business name";
                nameInput.placeholder = "Enter your name or business name";
            } else {
                nameLabel.textContent = "Volunteer full name";
                nameInput.placeholder = "Enter your full name";
            }

        });
    });

    document.querySelectorAll(".password-toggle").forEach(function (button) {
        button.addEventListener("click", function () {
            const input = document.getElementById(this.dataset.target);

            input.type = input.type === "password" ? "text" : "password";
        });
    });

    const form = document.getElementById("registerForm");

    form.addEventListener("submit", function (event) {

        const password = document.getElementById("password").value;
        const confirm = document.getElementById("confirmPassword").value;
        const message = document.getElementById("passwordMessage");

        if (password !== confirm) {
            event.preventDefault();
            message.textContent = "Passwords do not match.";
            message.style.color = "#c44848";
        } else {
            message.textContent = "";
        }

    });

});
