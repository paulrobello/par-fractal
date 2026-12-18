cask "par-fractal" do
arch arm: "aarch64", intel: "x86_64"

version "0.11.0"
sha256 arm:   "94c13a9847110d819eca4a44319c05f3bf991b1f6c47f49f24b0376878938e5e",
       intel: "731e951fcb3b8b76ce450b226e629ecd376a58fbb01b45728b970fae4f365a6a"

url "https://github.com/paulrobello/par-fractal/releases/download/v#{version}/par-fractal-macos-#{arch}.zip"
name "par-fractal"
desc "Cross-platform GPU-accelerated fractal renderer with 2D and 3D support"
homepage "https://github.com/paulrobello/par-fractal"

depends_on macos: ">= :catalina"

livecheck do
  url :homepage
  strategy :github_latest
end

app "par-fractal.app"

zap trash: [
  "~/Library/Application Support/par-fractal",
  "~/Library/Preferences/com.paulrobello.par-fractal.plist",
  "~/Library/Saved Application State/com.paulrobello.par-fractal.savedState",
]
end
