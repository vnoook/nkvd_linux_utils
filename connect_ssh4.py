import io
import csv
import uuid
import shlex
import fabric
import lu_conf
import paramiko
import linux_utils as lus
import concurrent.futures

# Настройки подключения
SSH_USER = lu_conf.user
SSH_PASSWORD = lu_conf.secret
TARGET_DIR = lu_conf.users_dir
file_csv = 'res/hosts.csv'
users_csv = 'res/users.csv'
time_out = 2
GREEN = '\033[0;32m'
RED = '\033[0;31m'
NC = '\033[0m'

# общий конфиг для всех соединений
utf8en_env = {'LANG': 'en_US.UTF-8', 'LC_ALL': 'en_US.UTF-8'}
config = fabric.Config(overrides={'sudo': {'password': lu_conf.secret, 'env': utf8en_env},
                                  'run': {'env': utf8en_env}})


# функция чтения файла и получения из него списка имён пользователей и их секреты
def read_users_csv(users_file) -> dict:
    users_from_file_dict = {}
    # чтение файла с пользователями
    with open(users_file, encoding='cp1251', newline='') as csvfile:
        row_csv_content = csv.reader(csvfile, delimiter=',')
        for row in row_csv_content:
            users_from_file_dict[row[0]] = row[1]
    return users_from_file_dict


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

    except Exception:
        return host_name, ""
    finally:
        client.close()


# функция сборки полного пути папки thunderbird (СТАРАЯ ПАПКА) из имени пользователя
def get_thunderbird_dir_path(user: str) -> str:
    thunderbird_path = shlex.quote("".join((lu_conf.users_dir, "/", user, lu_conf.thunderbird_dir)))
    return thunderbird_path


# функция сборки полного пути папки thunderbird (НОВАЯ ПАПКА) из имени пользователя
def get_thunderbird_new_dir_path(user: str) -> str:
    thunderbird_path_new = shlex.quote("".join((lu_conf.users_dir, "/", user, lu_conf.thunderbird_dir_new)))
    return thunderbird_path_new


# функция проверки существования файла
def file_exists(host_name: str, file_path: str) -> int:
    is_no_file_exists = 1
    conn = fabric.Connection(host=host_name, user=lu_conf.user,
                             connect_kwargs={"password": lu_conf.secret}, config=config)
    try:
        command = f"test -f {shlex.quote(file_path)}"
        # command = f"test -d {shlex.quote(file_path)}"
        rez = conn.sudo(command, warn=True, hide=True)
        is_no_file_exists = rez.return_code
    except Exception as _err:
        # print("\033[1;32m" + f'{host_name}, ошибка {_err}' + "\033[0m")
        return -1
    finally:
        conn.close()

    if is_no_file_exists == 1:
        is_file_exists = 0
    elif is_no_file_exists == 0:
        is_file_exists = 1
    else:
        is_file_exists = -1

    return is_file_exists


# функция проверки существования папки
def dir_exists(host_name: str, dir_path: str) -> int:
    is_no_dir_exists = 1
    conn = fabric.Connection(host=host_name, user=lu_conf.user,
                             connect_kwargs={"password": lu_conf.secret}, config=config)
    try:
        command = f"test -d {shlex.quote(dir_path)}"
        rez = conn.sudo(command, warn=True, hide=True)
        is_no_dir_exists = rez.return_code
    except Exception as _err:
        return -1
    finally:
        conn.close()

    if is_no_dir_exists == 1:
        is_dir_exists = 0
    elif is_no_dir_exists == 0:
        is_dir_exists = 1
    else:
        is_dir_exists = -1

    return is_dir_exists


# функция формирования строки папок для поиска файла prefs.js
def get_paths_for_search(host_name: str) -> str:
    list_of_paths = []
    users = get_folders_from_host(host_name)[1]
    for user in users:
        if user in users_dict:
            if dir_exists(host_name, get_thunderbird_dir_path(user)):
                list_of_paths.append(get_thunderbird_dir_path(user))
            if dir_exists(host_name, get_thunderbird_new_dir_path(user)):
                list_of_paths.append(get_thunderbird_new_dir_path(user))
    return ' '.join(list_of_paths)


# поиск всех файлов "prefs.js" на компьютере
def search_all_thunderbird_prefs(host_name: str) -> tuple[str, list[str]]:
    try:
        conn = fabric.Connection(host=host_name, user=lu_conf.user,
                                 connect_kwargs={"password": lu_conf.secret}, config=config)
        search_paths = get_paths_for_search(host_name)
        if search_paths:
            command = f'find {search_paths} -path "*thunderbird*" -type f -name "prefs.js" 2>/dev/null'
            rez = conn.sudo(command, warn=True, hide=True)

            # преобразую вывод в список путей
            files = rez.stdout.strip().splitlines()
            return host_name, files
        else:
            return host_name, []
    except Exception:
        return host_name, []
    finally:
        conn.close()


# функция закрытия всех копий в памяти
def thunderbird_close(host_name: str) -> bool:
    try:
        with fabric.Connection(host=host_name, user=lu_conf.user,
                               connect_kwargs={"password": lu_conf.secret}, config=config) as conn:
            rez = conn.sudo('pgrep -c thunderbird', warn=True, hide=True)
            if int(lus.del_simbols(rez.stdout)) >= 0:
                # rez = conn.sudo('pkill -9 thunderbird', warn=True, hide=True)
                rez = conn.sudo('true', warn=True, hide=True)
                if rez.return_code in (0, 1):
                    return True
                else:
                    print(f"{RED}На компьютере {host_name} закрыть все приложения thunderbird не удалось{NC}")
                    return False
            else:
                return False
    except Exception as err_:
        print(f"{RED}На компьютере {host_name} ошибка {err_}{NC}")
        return False


# функция создания копии конфигурационного файла
def thunderbird_cfg_copy(host_name: str, config_file: str) -> bool:
    try:
        with fabric.Connection(host=host_name, user=lu_conf.user,
                               connect_kwargs={"password": lu_conf.secret}, config=config) as conn:
            rez = conn.sudo(f'cp -p {shlex.quote(config_file)} {shlex.quote(config_file)}.mznso', warn=True, hide=True)
            if rez.ok:
                return True
            else:
                print(f"    {RED}На компьютере {host_name}"
                      f" сделать копию конфигурационного файла {shlex.quote(config_file)} не удалось{NC}")
                return False
    except Exception:
        return False


# функция редактирования конфигурационного файла
def thunderbird_file_edit(host_name: str, config_file: str) -> bool:
    try:
        with fabric.Connection(host=host_name, user=lu_conf.user,
                               connect_kwargs={"password": lu_conf.secret}, config=config) as conn:
            rez = conn.sudo(f'cat "{config_file}"', hide=True)
            if rez.ok:
                all_str_cfg_file = rez.stdout.splitlines()
                all_str_cfg_file_new = []

                for str_cfg_file in all_str_cfg_file:
                    # меняю hostname pop
                    # user_pref("mail.server.server2.hostname", "192.168.10.254");
                    substrings_hostname_pop = ['user_pref("mail.server.server', '.hostname', '192.168.10.254']
                    if all(sub in str_cfg_file for sub in substrings_hostname_pop):
                        # print(str_cfg_file)
                        str_cfg_file = str_cfg_file.replace('192.168.10.254', 'pop.yandex.ru')
                        # print(str_cfg_file)

                    # меняю port pop
                    # user_pref("mail.server.server2.port", 1110);
                    substrings_port_pop = ['user_pref("mail.server.server', '.port', '1110']
                    if all(sub in str_cfg_file for sub in substrings_port_pop):
                        # print(str_cfg_file)
                        str_cfg_file = str_cfg_file.replace('1110', '995')
                        # print(str_cfg_file)

                    # меняю socketType
                    # user_pref("mail.server.server1.socketType", 0)
                    substrings_sockettype = ['mail.server.server', '.socketType', '0']
                    if all(sub in str_cfg_file for sub in substrings_sockettype):
                        # print(str_cfg_file)
                        str_cfg_file = str_cfg_file.replace('0', '3')
                        # print(str_cfg_file)

                    # меняю hostname smtp
                    # user_pref("mail.smtpserver.smtp1.hostname", "192.168.10.254");
                    substrings_hostname_smtp = ['user_pref("mail.smtpserver.smtp', '.hostname', '192.168.10.254']
                    if all(sub in str_cfg_file for sub in substrings_hostname_smtp):
                        # print(str_cfg_file)
                        str_cfg_file = str_cfg_file.replace('192.168.10.254', 'smtp.yandex.ru')
                        # print(str_cfg_file)

                    # меняю port smtp
                    # user_pref("mail.smtpserver.smtp1.port", 1025);
                    substrings_port_smtp = ['user_pref("mail.smtpserver.smtp', '.port', '1025']
                    if all(sub in str_cfg_file for sub in substrings_port_smtp):
                        # print(str_cfg_file)
                        str_cfg_file = str_cfg_file.replace('1025', '465')
                        # print(str_cfg_file)

                    # меняю try_ssl
                    # user_pref("mail.smtpserver.smtp1.try_ssl", 0)
                    substrings_try_ssl = ['user_pref("mail.smtpserver.smtp', '.try_ssl', '0']
                    if all(sub in str_cfg_file for sub in substrings_try_ssl):
                        # print(str_cfg_file)
                        str_cfg_file = str_cfg_file.replace('0', '3')
                        # print(str_cfg_file)

                    all_str_cfg_file_new.append(str_cfg_file)

                # Собираем текст нового файла в переменную
                new_config_file = "\n".join(all_str_cfg_file_new) + "\n"

                # Задаем путь для временного файла на удаленном ПК
                tmp_remote_path = f"/tmp/prefs_{uuid.uuid4().hex}.js"
                # Передаем текст (через io.StringIO) во временный файл на удаленный ПК
                conn.put(io.BytesIO(new_config_file.encode('utf-8')), remote=tmp_remote_path)

                # Переносим содержимое в рабочий файл (config_file) и удаляем временный
                # cmd = f'cp "{shlex.quote(tmp_remote_path)}" "{shlex.quote(config_file)}" && '
                #        f'chown --reference="{shlex.quote(config_file)}.mznso" "{shlex.quote(config_file)}" && '
                #        f'chmod --reference="{shlex.quote(config_file)}.mznso" "{shlex.quote(config_file)}" && '
                #        f'rm -f "{shlex.quote(tmp_remote_path)}"'







                rez = conn.sudo(f'cp "{tmp_remote_path}" "{config_file}"')
                if not rez.ok:
                    print("Ошибка:", rez.stderr)
                rez = conn.sudo(f'chown --reference="{config_file}.mznso" "{config_file}"')
                if not rez.ok:
                    print("Ошибка:", rez.stderr)
                rez = conn.sudo(f'chmod --reference="{config_file}.mznso" "{config_file}"')
                if not rez.ok:
                    print("Ошибка:", rez.stderr)
                rez = conn.sudo(f'rm -f "{tmp_remote_path}"')
                if not rez.ok:
                    print("Ошибка:", rez.stderr)

                # chown --reference="/path/to/prefs.js.bak" "/path/to/prefs.js"
                # rez2 = conn.sudo(f'chown --reference="{config_file}.mznso" "{config_file}"]', hide=True)
                # print(rez2.ok)
                return True
            else:
                print(f"    {RED} файл {config_file} не удалось прочесть{NC}")
                return False
    except Exception:
        return False


# функция обработки нужных найденых файлов prefs.js на компьютере
def process_prefs_files(host: str, list_paths: list) -> bool:
    for file in list_paths:
        print("-"*55)
        print(host, file)
        if thunderbird_close(host):
            # print(f"    программа закрыта", end="")
            # print(f".", end="")
            if thunderbird_cfg_copy(host, file):
                # print(f"    конфигурация скопирована", end="")
                # print(f".", end="")
                thunderbird_file_edit(host, file)
                # print(f"    конфигурация поредактирована")
                # print(f".")
    # else:
    #     return False
    return True


def main():
    # Запуск опроса в несколько потоков для скорости
    print("\033[1;32m" + "Начинаю сбор данных с компьютеров ..." + "\033[0m")
    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
        # получение списка всех компов
        results = executor.map(search_all_thunderbird_prefs, comp_list)
    print("\033[1;32m" + "Сбор данных закончен, начинаю обработку ..." + "\033[0m")

    for host, output in results:
        # print("*"*100)
        # print(host, output)
        # process_prefs_files(host, output)
        if output:
            # print(host, output)
            proc_res = process_prefs_files(host, output)
            if proc_res:
                # print(','.join((host, lus.get_host_ip(host), str(proc_res))))
                comp_dict[host] = ','.join((host, lus.get_host_ip(host), str(proc_res)))
            else:
                # print(host, lus.get_host_ip(host), "\033[1;31mFalse1\033[0m", sep=",")
                comp_dict[host] = ','.join((host, lus.get_host_ip(host), "\033[1;31mFalse1\033[0m"))
        else:
            # print(host, lus.get_host_ip(host), "\033[1;31mFalse2\033[0m", sep=",")
            comp_dict[host] = ','.join((host, lus.get_host_ip(host), "\033[1;31mFalse2\033[0m"))
    print("**"*100)
    for host in comp_dict:
        print(comp_dict[host])


if __name__ == "__main__":
    comp_list = lus.read_file_csv(file_csv)
    users_dict = read_users_csv(users_csv)
    comp_dict = {}

    main()

# ******************************************************************************
# # функция сборки полного пути файла из имени пользователя
# def get_thunderbird_file_path(user: str) -> str:
#     thunderbird_path = shlex.quote("".join((lu_conf.users_dir, "/",
#                                             user,
#                                             lu_conf.thunderbird_dir,
#                                             lu_conf.thunderbird_profile,
#                                             lu_conf.thunderbird_file)))
#     return thunderbird_path
# ******************************************************************************
# print(f'cp "{tmp_remote_path}" "{config_file}"')
# print(f'cp {shlex.quote(tmp_remote_path)} {shlex.quote(config_file)}')
# ******************************************************************************
