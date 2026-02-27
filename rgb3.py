#!/usr/bin/env python3
import time
import hid
import sys

VID = 0x125f
PID = 0x7505

# En tu enumeración viste usage_page 0xff01 en /dev/hidraw5.
# Igual probamos fallback por si cambia.
CANDIDATE_USAGE_PAGES = [0xff01, 0xff00, 0x00ff]  # 0xff a veces aparece como 0x00ff

# Report ID que ya te funcionó en el one-liner
REPORT_ID = 0x07

# Payload base (lo que tú ya estabas usando) – ojo: aquí SOLO tocamos bytes de color
BASE = [
    REPORT_ID,
    0xA3, 0x00, 0x00,
    0x07, 0x00, 0x38, 0x00,
    0x01,
    # A partir de aquí, vamos a usar (R,G,B) en 3 bytes:
    0xFF, 0xFF, 0xFF
]

REPORT_LEN = 72

def pad72(data):
    if len(data) > REPORT_LEN:
        raise ValueError(f"Report demasiado largo: {len(data)} > {REPORT_LEN}")
    return data + [0x00] * (REPORT_LEN - len(data))

def find_candidate_devices():
    devs = hid.enumerate(VID, PID)
    # Ordenamos para priorizar vendor pages y luego por interface_number
    def score(d):
        up = d.get("usage_page", 0)
        iface = d.get("interface_number", -1)
        # Mejor score si usage_page está en candidates, sobre todo 0xff01
        if up == 0xff01:
            s = 0
        elif up == 0xff00:
            s = 1
        elif up == 0x00ff or up == 0xff:
            s = 2
        else:
            s = 10
        return (s, iface)
    return sorted(devs, key=score)

def open_first_working():
    devs = find_candidate_devices()
    if not devs:
        print("❌ No se encontraron dispositivos HID para VID/PID.")
        return None, None

    print("Dispositivos encontrados:")
    for d in devs:
        print(f" - path={d.get('path')} iface={d.get('interface_number')} "
              f"usage_page={hex(d.get('usage_page',0))} usage={hex(d.get('usage',0))}")

    # Intentamos primero usage_pages candidatos, si no, intentamos cualquiera del VID/PID
    candidates = []
    for up in CANDIDATE_USAGE_PAGES:
        candidates.extend([d for d in devs if d.get("usage_page") == up])
    if not candidates:
        candidates = devs[:]  # fallback

    last_err = None
    for d in candidates:
        path = d.get("path")
        try:
            h = hid.device()
            h.open_path(path)
            print(f"✅ Abierto OK: {path} (iface={d.get('interface_number')}, usage_page={hex(d.get('usage_page',0))})")
            return h, d
        except OSError as e:
            last_err = e
            print(f"⚠️ No pude abrir {path}: {e}")
            continue

    print(f"❌ No se pudo abrir ningún path. Último error: {last_err}")
    return None, None

def send_color(h, r, g, b):
    data = BASE[:]
    # Colores en los últimos 3 bytes del BASE (R,G,B)
    data[-3] = r & 0xFF
    data[-2] = g & 0xFF
    data[-1] = b & 0xFF
    report = pad72(data)
    # hidapi en Linux: send_feature_report incluye el Report ID al inicio (ya lo tenemos)
    n = h.send_feature_report(report)
    return n

def main():
    h, info = open_first_working()
    if h is None:
        print("\nSugerencias rápidas:")
        print("  1) Revisa permisos de /dev/hidraw*: necesitas udev rule (te dejo abajo).")
        print("  2) Prueba correr como root: sudo python xpg_alpha_rgb_test.py")
        print("  3) Cierra daemons tipo 'openrgb', 'ratbagd', etc. si están activos.")
        sys.exit(1)

    colors = [
        ("ROJO",   (255, 0, 0)),
        ("VERDE",  (0, 255, 0)),
        ("AZUL",   (0, 0, 255)),
        ("BLANCO", (255, 255, 255)),
        ("MORADO", (180, 0, 255)),
        ("CIAN",   (0, 255, 255)),
        ("AMARILLO",(255, 255, 0)),
        ("APAGAR", (0, 0, 0)),
    ]

    try:
        print("\n🔁 Ciclando colores (Ctrl+C para salir)...")
        i = 0
        while True:
            name, (r,g,b) = colors[i % len(colors)]
            try:
                n = send_color(h, r, g, b)
                print(f"📤 {name:8} -> RGB({r},{g},{b})  bytes_enviados={n}")
            except OSError as e:
                print(f"❌ Error enviando report: {e}")
                print("   Reintentando abrir dispositivo...")
                try:
                    h.close()
                except Exception:
                    pass
                time.sleep(0.2)
                h, info = open_first_working()
                if h is None:
                    print("❌ Ya no se pudo reabrir. Saliendo.")
                    sys.exit(2)
            time.sleep(0.6)
            i += 1
    except KeyboardInterrupt:
        print("\n👋 Saliendo...")
    finally:
        try:
            h.close()
        except Exception:
            pass

if __name__ == "__main__":
    main()
