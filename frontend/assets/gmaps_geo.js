window.dash_clientside = Object.assign({}, window.dash_clientside, {
  gmaps: {
    get_position: function (req) {
      if (!req || !req.request) {
        return window.dash_clientside.no_update;
      }

      if (!navigator.geolocation) {
        return { error: "Geolocation not supported" };
      }

      return new Promise((resolve) => {
        navigator.geolocation.getCurrentPosition(
          (pos) => resolve({ lat: pos.coords.latitude, lon: pos.coords.longitude }),
          (err) =>
            resolve({
              error: err && err.message ? err.message : "Permission denied",
            }),
          { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
        );
      });
    },
  },
});
