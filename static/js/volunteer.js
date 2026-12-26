
let volunteerMap = null;
let volunteerMarker = null;
let routeLayer = null;
let qrScanner = null;

function initializeMap() {

    if (volunteerMap) return;

    // Hyderabad as initial map view.
    volunteerMap = L.map("volunteerMap").setView(
        [17.3850, 78.4867], 11
    );

    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        attribution: "&copy; OpenStreetMap contributors",
        maxZoom: 19
    }).addTo(volunteerMap);
}


function getMyLocation() {

    initializeMap();

    const message = document.getElementById("gpsMessage");

    if (!navigator.geolocation) {
        message.textContent = "GPS is not supported by this browser.";
        return;
    }

    message.textContent = "Getting your current location...";

    navigator.geolocation.getCurrentPosition(

        function (position) {

            const lat = position.coords.latitude;
            const lng = position.coords.longitude;

            if (volunteerMarker) {
                volunteerMap.removeLayer(volunteerMarker);
            }

            volunteerMarker = L.marker([lat, lng])
                .addTo(volunteerMap)
                .bindPopup("Your current location")
                .openPopup();

            volunteerMap.setView([lat, lng], 15);

            message.textContent = "Your current location is displayed.";

            fetch("/update_volunteer_location", {
                method: "POST",
                headers: {
                    "Content-Type": "application/json"
                },
                body: JSON.stringify({
                    latitude: lat,
                    longitude: lng
                })
            });

        },

        function (error) {
            message.textContent =
                "Location unavailable. Please allow GPS access.";
        },

        {
            enableHighAccuracy: true,
            timeout: 15000
        }

    );
}


async function showRoute(pickup, destination) {

    initializeMap();

    const message = document.getElementById("gpsMessage");

    message.textContent = "Finding pickup and destination locations...";

    try {

        async function geocode(place) {

            const response = await fetch(
                "https://nominatim.openstreetmap.org/search?format=json&limit=1&q=" +
                encodeURIComponent(place + ", Hyderabad, India")
            );

            const results = await response.json();

            if (!results.length) {
                throw new Error("Location not found: " + place);
            }

            return [
                Number(results[0].lat),
                Number(results[0].lon)
            ];
        }

        const pickupPoint = await geocode(pickup);
        const destinationPoint = await geocode(destination);

        if (routeLayer) {
            volunteerMap.removeLayer(routeLayer);
        }

        routeLayer = L.featureGroup([
            L.marker(pickupPoint).bindPopup("Food pickup location"),
            L.marker(destinationPoint).bindPopup("NGO delivery location")
        ]).addTo(volunteerMap);

        volunteerMap.fitBounds(routeLayer.getBounds(), {
            padding: [40, 40]
        });

        message.textContent =
            "Pickup and delivery locations displayed on the map. " +
            "This is a location map, not a turn-by-turn route.";

    } catch (error) {

        message.textContent = error.message;

    }

}


async function startScanner(deliveryId) {

    const panel = document.getElementById("scannerPanel");

    panel.hidden = false;

    panel.scrollIntoView({
        behavior: "smooth"
    });

    document.getElementById("scanMessage").textContent =
        "Allow camera access and scan the QR code.";

    try {

        if (qrScanner) {
            await stopScanner();
        }

        qrScanner = new Html5Qrcode("qr-reader");

        await qrScanner.start(
            { facingMode: "environment" },
            { fps: 10, qrbox: { width: 230, height: 230 } },

            async function (decodedText) {

                await stopScanner();

                const response = await fetch("/verify_delivery_qr", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json"
                    },
                    body: JSON.stringify({
                        token: decodedText,
                        delivery_id: deliveryId
                    })
                });

                const result = await response.json();

                document.getElementById("scanMessage").textContent =
                    result.message;

                if (result.success) {
                    setTimeout(function () {
                        window.location.reload();
                    }, 1500);
                }

            }

        );

    } catch (error) {

        document.getElementById("scanMessage").textContent =
            "Camera access failed. Check browser camera permissions.";

    }

}


async function stopScanner() {

    if (qrScanner) {

        try {
            if (qrScanner.isScanning) {
                await qrScanner.stop();
            }
            qrScanner.clear();
        } catch (error) {
            console.log(error);
        }

        qrScanner = null;
    }

}


document.addEventListener("DOMContentLoaded", function () {
    initializeMap();
});
