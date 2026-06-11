import socket
import serial
import serial.tools.list_ports
import threading
import time
import sys
import tkinter as tk
from tkinter import ttk
from tkinter import messagebox

# Глобальные переменные для управления ресурсами
ser = None
server_socket = None
client_socket = None
bridge_active = False
gui_bridge_thread = None

# Глобальные переменные GUI для обновления статуса
status_label = None


def get_ports_list():
    """Возвращает список только имен доступных COM-портов."""
    return [port.device for port in serial.tools.list_ports.comports()]


def print_available_ports():
    """Функция находит и красиво выводит все доступные COM-порты в консоль."""
    ports = serial.tools.list_ports.comports()
    print("\n=== СПИСОК ДОСТУПНЫХ COM-ПОРТОВ В СИСТЕМЕ ===")
    if not ports:
        print("Доступные COM-порты не найдены! Проверьте подключение устройств.")
        print("=============================================\n")
        return
    for port in sorted(ports):
        print(f"-> Имя: {port.device} | Описание: {port.description}")
    print("=============================================\n")


def update_gui_status(text, color):
    """Безопасное обновление статуса в GUI из любого потока."""
    if status_label:
        status_label.config(text=text, foreground=color)


def run_bridge_logic(tcp_port, com_port, baud_rate, log_widget=None):
    """Основная логика моста, которая работает и в консоли, и в GUI."""
    global ser, server_socket, client_socket, bridge_active

    def log_message(text):
        if log_widget:
            log_widget.insert(tk.END, text + "\n")
            log_widget.see(tk.END)
        else:
            sys.stdout.write(text + "\n")
            sys.stdout.flush()

    def log_raw_text(text):
        if log_widget:
            log_widget.insert(tk.END, text)
            log_widget.see(tk.END)
        else:
            sys.stdout.write(text)
            sys.stdout.flush()

    try:
        ser = serial.Serial(com_port, baud_rate, timeout=0.1)
        log_message(f"Успешно открыт COM-порт {com_port} на скорости {baud_rate}")
    except Exception as e:
        log_message(f"[ОШИБКА] Не удалось открыть порт '{com_port}': {e}")
        update_gui_status("🔴 Ошибка открытия COM-порта", "red")
        return

    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        server_socket.bind(('0.0.0.0', tcp_port))
        server_socket.listen(1)
        log_message(f"TCP-сервер запущен. Ожидаем подключения на порту {tcp_port}...")
        update_gui_status("🟡 Мост запущен, ожидание клиента...", "#D4A373")  # Горчичный цвет
    except Exception as e:
        log_message(f"Ошибка запуска TCP-сервера: {e}")
        ser.close()
        update_gui_status("🔴 Ошибка запуска TCP-сервера", "red")
        return

    try:
        bridge_active = True
        while bridge_active:
            server_socket.settimeout(0.5)
            try:
                client_socket, client_address = server_socket.accept()
            except socket.timeout:
                continue

            log_message(f"\n[СЕТЬ] Клиент подключен: {client_address}\n")
            # Динамически обновляем статус информацией о подключенном IP
            update_gui_status(f"🟢 Клиент: {client_address[0]} (Порт: {client_address[1]})", "green")

            client_socket.settimeout(0.5)

            def com_to_tcp():
                global bridge_active, ser, client_socket
                while bridge_active:
                    try:
                        if ser and ser.is_open and ser.in_waiting:
                            data = ser.read(ser.in_waiting)
                            text_chunk = data.decode('utf-8', errors='replace')
                            log_raw_text(text_chunk)
                            client_socket.sendall(data)
                    except:
                        break
                    time.sleep(0.01)

            t = threading.Thread(target=com_to_tcp, daemon=True)
            t.start()

            try:
                while bridge_active:
                    try:
                        data = client_socket.recv(4096)
                        if not data:
                            break
                        log_message(
                            f"\n[TCP -> UART] Получено байт: {len(data)} | Данные (HEX): {data.hex().upper()} | Текст: {data}")
                        if ser and ser.is_open:
                            ser.write(data)
                    except socket.timeout:
                        continue
            except socket.error:
                log_message("\n[СЕТЬ] Сбой соединения.")
            finally:
                try:
                    client_socket.close()
                except:
                    pass
                log_message("\n[СЕТЬ] Соединение закрыто. Ожидаем новое подключение...")
                if bridge_active:
                    update_gui_status("🟡 Мост запущен, ожидание клиента...", "#D4A373")

    except KeyboardInterrupt:
        log_message("\nОстановка скрипта...")
    finally:
        bridge_active = False
        if ser:
            try:
                ser.close()
            except:
                pass
        if server_socket:
            try:
                server_socket.close()
            except:
                pass
        log_message("Порты закрыты.")


def start_gui():
    """Создание графического интерфейса программы."""
    global bridge_active, gui_bridge_thread, status_label

    root = tk.Tk()
    root.title("TCP-COM Bridge")
    root.geometry("550x500")
    root.minsize(450, 400)

    # Панель настроек
    settings_frame = ttk.LabelFrame(root, text=" Настройки подключения ", padding=10)
    settings_frame.pack(fill=tk.X, padx=10, pady=10)

    # 1. Выбор COM-порта
    ttk.Label(settings_frame, text="COM Порт:").grid(row=0, column=0, sticky=tk.W, padx=5, pady=5)
    com_box = ttk.Combobox(settings_frame, values=get_ports_list(), width=12)
    com_box.grid(row=0, column=1, padx=5, pady=5)
    if com_box['values']:
        com_box.current(0)
    else:
        com_box.set("COM4")

    # 2. Поле ввода Baud Rate
    ttk.Label(settings_frame, text="Baud Rate:").grid(row=0, column=2, sticky=tk.W, padx=5, pady=5)
    baud_entry = ttk.Entry(settings_frame, width=12)
    baud_entry.insert(0, "115200")
    baud_entry.grid(row=0, column=3, padx=5, pady=5)

    # 3. Поле ввода TCP Port
    ttk.Label(settings_frame, text="TCP Порт:").grid(row=1, column=0, sticky=tk.W, padx=5, pady=5)
    tcp_entry = ttk.Entry(settings_frame, width=12)
    tcp_entry.insert(0, "5001")
    tcp_entry.grid(row=1, column=1, padx=5, pady=5)

    # Панель Статуса подключения
    status_frame = ttk.LabelFrame(root, text=" Текущий статус моста ", padding=10)
    status_frame.pack(fill=tk.X, padx=10, pady=5)

    status_label = ttk.Label(status_frame, text="🔴 Мост остановлен", font=("Arial", 10, "bold"), foreground="red")
    status_label.pack(anchor=tk.W)

    # Кнопка Запуск / Стоп
    def on_toggle_bridge():
        global bridge_active, gui_bridge_thread
        if not bridge_active:
            com = com_box.get().strip()
            try:
                baud = int(baud_entry.get().strip())
                tcp = int(tcp_entry.get().strip())
            except ValueError:
                messagebox.showerror("Ошибка", "Скорость и TCP-порт должны быть числами!")
                return

            com_box.config(state='disabled')
            baud_entry.config(state='disabled')
            tcp_entry.config(state='disabled')
            btn_action.config(text="Остановить мост")

            log_text.delete("1.0", tk.END)

            gui_bridge_thread = threading.Thread(
                target=run_bridge_logic,
                args=(tcp, com, baud, log_text),
                daemon=True
            )
            gui_bridge_thread.start()
        else:
            bridge_active = False
            if server_socket:
                server_socket.close()

            com_box.config(state='normal')
            baud_entry.config(state='normal')
            tcp_entry.config(state='normal')
            btn_action.config(text="Запустить мост")
            update_gui_status("🔴 Мост остановлен", "red")

    btn_action = ttk.Button(settings_frame, text="Запустить мост", command=on_toggle_bridge, width=18)
    btn_action.grid(row=1, column=2, columnspan=2, padx=5, pady=5, sticky=tk.E)

    # Текстовое поле для логов
    log_frame = ttk.LabelFrame(root, text=" Лог работы и данные UART ", padding=5)
    log_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=5)

    log_text = tk.Text(log_frame, wrap=tk.WORD, height=12)
    log_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    scrollbar = ttk.Scrollbar(log_frame, command=log_text.yview)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    log_text.config(yscrollcommand=scrollbar.set)

    # Обновление списка портов при клике
    def refresh_ports(event):
        com_box['values'] = get_ports_list()

    com_box.bind("<Button-1>", refresh_ports)

    root.mainloop()


if __name__ == '__main__':
    DEFAULT_BAUDRATE = 115200
    DEFAULT_TCP_PORT = 5001

    if len(sys.argv) > 1:
        com_param = sys.argv

        if len(sys.argv) >= 3:
            try:
                baud_param = int(sys.argv)
            except ValueError:
                print(f"[ОШИБКА] Скорость должна быть числом! Вы ввели: {sys.argv}")
                sys.exit(1)
        else:
            baud_param = DEFAULT_BAUDRATE

        if len(sys.argv) >= 4:
            try:
                tcp_param = int(sys.argv)
            except ValueError:
                print(f"[ОШИБКА] TCP порт должен быть числом! Вы ввели: {sys.argv}")
                sys.exit(1)
        else:
            tcp_param = DEFAULT_TCP_PORT

        print_available_ports()
        run_bridge_logic(tcp_port=tcp_param, com_port=com_param, baud_rate=baud_param)
    else:
        start_gui()
