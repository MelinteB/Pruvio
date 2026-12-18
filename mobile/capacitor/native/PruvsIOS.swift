import AuthenticationServices
import CryptoKit
import LocalAuthentication
import Security
import Capacitor
import UIKit

@objc(PruvsSceneDelegate)
final class PruvsSceneDelegate: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    func scene(_ scene: UIScene, willConnectTo session: UISceneSession,
               options connectionOptions: UIScene.ConnectionOptions) {
        guard let scene = scene as? UIWindowScene else { return }
        let root = UIViewController()
        root.view.backgroundColor = .systemBackground
        let core = PruvsController(nibName: nil, bundle: nil)
        let main = UIWindow(windowScene: scene)
        window = main
        (UIApplication.shared.delegate as? AppDelegate)?.window = main
        main.rootViewController = root
        root.addChild(core)
        let content = core.view!
        content.translatesAutoresizingMaskIntoConstraints = false
        root.view.addSubview(content)
        let safe = root.view.safeAreaLayoutGuide
        NSLayoutConstraint.activate([
            content.topAnchor.constraint(equalTo: safe.topAnchor),
            content.bottomAnchor.constraint(equalTo: safe.bottomAnchor),
            content.leadingAnchor.constraint(equalTo: safe.leadingAnchor),
            content.trailingAnchor.constraint(equalTo: safe.trailingAnchor)
        ])
        core.didMove(toParent: root)
        main.makeKeyAndVisible()
        route(connectionOptions.urlContexts)
    }
    func scene(_ scene: UIScene, openURLContexts contexts: Set<UIOpenURLContext>) {
        route(contexts)
    }
    private func route(_ contexts: Set<UIOpenURLContext>) {
        for context in contexts {
            _ = ApplicationDelegateProxy.shared.application(UIApplication.shared, open: context.url, options: [:])
        }
    }
}

@objc(PruvsController)
final class PruvsController: CAPBridgeViewController {
    override func capacitorDidLoad() {
        bridge?.registerPluginInstance(PruvsAuthTab())
        bridge?.registerPluginInstance(PruvsBiometrics())
        #if targetEnvironment(simulator) && DEBUG
        print("Pruvs bridge initialized")
        if ProcessInfo.processInfo.environment["PRUVS_SMOKE"] == "1" {
            checkScreen(90)
        }
        #endif
    }
    #if targetEnvironment(simulator) && DEBUG
    private func checkScreen(_ remaining: Int) {
        guard remaining > 0 else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
            guard let self = self else { return }
            let script = """
            (() => {
              const visible = el => el.getClientRects().length > 0
              const fields = [...document.querySelectorAll('input,button,a[href]')].filter(visible)
              return document.readyState === 'complete' && document.body.innerText.trim().length > 15 && fields.length >= 2
            })()
            """
            self.webView?.evaluateJavaScript(script) { result, _ in
                if remaining % 10 == 0 { print("Pruvs UI check", remaining, result as? Bool ?? false, String(describing: self.webView?.url?.host)) }
                if result as? Bool == true {
                    let dir = FileManager.default.urls(for: .documentDirectory, in: .userDomainMask)[0]
                    try? "ready".write(to: dir.appendingPathComponent("pruvs-ready"), atomically: true, encoding: .utf8)
                } else { self.checkScreen(remaining - 1) }
            }
        }
    }
    #endif
}

@objc(PruvsAuthTab)
final class PruvsAuthTab: CAPPlugin, CAPBridgedPlugin, ASWebAuthenticationPresentationContextProviding {
    let identifier = "PruvsAuthTab"
    let jsName = "PruvsAuthTab"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "available", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "open", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "cancel", returnType: CAPPluginReturnPromise)
    ]
    private var current: ASWebAuthenticationSession?
    private weak var anchor: UIWindow?
    func presentationAnchor(for session: ASWebAuthenticationSession) -> ASPresentationAnchor {
        anchor ?? ASPresentationAnchor()
    }

    @objc func available(_ call: CAPPluginCall) { call.resolve(["supported": true]) }
    @objc func cancel(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            self.current?.cancel()
            call.resolve()
        }
    }
    @objc func open(_ call: CAPPluginCall) {
        DispatchQueue.main.async {
            guard self.current == nil, let window = self.bridge?.viewController?.view.window,
                  let scheme = Bundle.main.bundleIdentifier,
                  let raw = call.getString("url"), let url = URL(string: raw),
                  url.scheme == "https", url.host == "PRUVS_API_HOST", url.port == nil,
                  url.user == nil, url.password == nil,
                  url.path.range(of: "^/api/v1/auth/social/[a-z]+/start$", options: .regularExpression) != nil
            else { call.reject("Cannot start sign-in"); return }
            self.anchor = window
            let session = ASWebAuthenticationSession(url: url, callbackURLScheme: scheme) { callback, error in
                DispatchQueue.main.async {
                    self.current = nil
                    if let callback = callback, callback.scheme == scheme,
                       callback.host == "auth", callback.path == "/complete" {
                        // The JS client checks state before exchanging the single-use code.
                        call.resolve(["url": callback.absoluteString])
                    } else if (error as? ASWebAuthenticationSessionError)?.code == .canceledLogin {
                        call.resolve(["cancelled": true])
                    } else { call.reject("Sign-in did not finish") }
                }
            }
            session.presentationContextProvider = self
            self.current = session
            if !session.start() { self.current = nil; call.reject("Cannot open sign-in") }
        }
    }
}

@objc(PruvsBiometrics)
final class PruvsBiometrics: CAPPlugin, CAPBridgedPlugin {
    let identifier = "PruvsBiometrics"
    let jsName = "PruvsBiometrics"
    let pluginMethods: [CAPPluginMethod] = [
        CAPPluginMethod(name: "authenticate", returnType: CAPPluginReturnPromise),
        CAPPluginMethod(name: "forget", returnType: CAPPluginReturnPromise)
    ]
    private let queue = DispatchQueue(label: "io.pruvs.core.device-proof")
    private func field(_ call: CAPPluginCall, _ name: String) -> String? {
        guard let value = call.getString(name), value.utf8.count == 64,
              value.range(of: "^[0-9a-f]{64}$", options: .regularExpression) != nil else { return nil }
        return value
    }
    @objc func forget(_ call: CAPPluginCall) {
        guard let device = field(call, "device") else { call.reject("Invalid device"); return }
        queue.async {
            UserDefaults.standard.removeObject(forKey: "pruvs.se." + device)
            call.resolve()
        }
    }
    @objc func authenticate(_ call: CAPPluginCall) {
        guard let device = field(call, "device"), let nonce = field(call, "nonce"),
              let action = call.getString("action"), ["login", "enroll"].contains(action),
              SecureEnclave.isAvailable else { call.reject("Device unavailable"); return }
        queue.async {
            let context = LAContext()
            context.localizedFallbackTitle = ""
            context.localizedReason = call.getString("reason") ?? "Pruvs"
            let name = "pruvs.se." + device
            let store = UserDefaults.standard
            do {
                let key: SecureEnclave.P256.Signing.PrivateKey
                if action == "enroll" {
                    guard store.data(forKey: name) == nil,
                          let policy = SecAccessControlCreateWithFlags(nil,
                              kSecAttrAccessibleWhenPasscodeSetThisDeviceOnly,
                              [.privateKeyUsage, .biometryCurrentSet], nil)
                    else { call.reject("Enrollment unavailable"); return }
                    key = try SecureEnclave.P256.Signing.PrivateKey(accessControl: policy, authenticationContext: context)
                } else {
                    guard let blob = store.data(forKey: name) else {
                        call.reject("Sign in again", "invalid_key"); return
                    }
                    key = try SecureEnclave.P256.Signing.PrivateKey(dataRepresentation: blob, authenticationContext: context)
                }
                // Compatibility prefix for the existing server's v1 device proof.
                let message = Data("pruvs-android-v1:\(action):\(device):\(nonce)".utf8)
                let proof = try key.signature(for: message).derRepresentation.base64EncodedString()
                if action == "enroll" {
                    // Only the hardware-wrapped representation leaves the Secure Enclave.
                    store.set(key.dataRepresentation, forKey: name)
                    call.resolve(["signature": proof, "public_key": key.publicKey.derRepresentation.base64EncodedString()])
                } else { call.resolve(["signature": proof]) }
            } catch { call.reject("Biometric verification did not finish") }
        }
    }
}
