import csv
import lu_conf
import paramiko
import linux_utils
import concurrent.futures
import connect_ssh2 as cs2

# Настройки подключения
SSH_USER = lu_conf.user
SSH_PASSWORD = lu_conf.secret
TARGET_DIR = lu_conf.users_dir
file_csv = 'res/hosts.csv'
users_csv = 'res/users.csv'
time_out = 2


# функция чтения файла и получения из него списка имён пользователей и их секреты
def read_users_csv(users_file) -> dict:
    users_dict = {}
    # чтение файла с пользователями
    with open(users_file, encoding='cp1251', newline='') as csvfile:
        row_csv_content = csv.reader(csvfile, delimiter=',')
        for row in row_csv_content:
            users_dict[row[0]] = row[1]
    return users_dict


# функция получения содержимого папки с пользователями на компе host
def get_folders_from_host(host_name) -> tuple:
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        # Подключение к хосту
        client.connect(
            hostname=host_name,
            username=SSH_USER,
            password=SSH_PASSWORD,
            timeout=time_out
        )
        # Команда выводит только имена папок (тип d) в указанной директории
        # -maxdepth 1 и -mindepth 1 исключают саму папку и вложенные подпапки
        command = f"find {TARGET_DIR} -mindepth 1 -maxdepth 1 -type d -printf '%f\\n'"
        stdin, stdout, stderr = client.exec_command(command)

        folders = stdout.read().decode("utf-8").strip().split("\n")
        errors = stderr.read().decode("utf-8").strip()

        if errors:
            return host_name, ""

        # Фильтруем пустые строки, если папок нет
        folders = [f for f in folders if f]
        return host_name, folders if folders else ""

    except Exception as e:
        return host_name, ""
    finally:
        client.close()


def get_thunderbirds_files(users:list) -> list:
    thunderbirds_files = []
    for user in users:
        # if user in users_dict.keys():
        thunderbird_file_path = "".join((lu_conf.users_dir,"/",user,lu_conf.thunderbird_dir,lu_conf.thunderbird_file))
        thunderbirds_files.append(thunderbird_file_path)
    return thunderbirds_files


def main():
    comp_list = linux_utils.read_file_csv(file_csv)
    users_dict = read_users_csv(users_csv)
    comp_dict = {}

    # Запуск опроса в несколько потоков для скорости
    # print("\033[1;32m" + "Начинаю сбор данных с компьютеров ..." + "\033[0m")
    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
        results = executor.map(get_folders_from_host, comp_list)
    # print("\033[1;32m" + "Сбор данных закончен, начинаю обработку ..." + "\033[0m")
    # print()

    for host, output in results:
        # print(",".join((host, linux_utils.get_host_ip(host), str(output))))
        if isinstance(output, list):
            # print(",".join((host, linux_utils.get_host_ip(host), str(output))))
            comp_dict[host] = get_thunderbirds_files(output)

    for k,v in comp_dict.items():
        print(k,v)
        # print(",".join((k, linux_utils.get_host_ip(k), str(v))))


if __name__ == "__main__":
    main()
