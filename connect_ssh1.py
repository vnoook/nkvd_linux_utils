import fabric
import concurrent.futures

import linux_utils
import lu_conf  # файл с доступами
import linux_utils as lus


file_csv = 'res/hosts.csv'


def updater(comp: str) -> bool:
    host_online =  lus.check_host_accessibility(comp)
    host_ip = lus.get_host_ip(comp)
    comp_dict[comp] = ','.join((host_ip, ''))
    # print(comp_dict)

    if host_online:
        # общий конфиг для всех соединений
        utf8en_env = {'LANG': 'en_US.UTF-8', 'LC_ALL': 'en_US.UTF-8'}
        config = fabric.Config(overrides={'sudo': {'password': lu_conf.secret, 'env': utf8en_env},
                                          'run': {'env': utf8en_env}})
        conn = fabric.Connection(host=comp, user=lu_conf.user,
                                 connect_kwargs={"password": lu_conf.secret}, config=config)
        try:
            # поиск чего-то на компах
            # rez = conn.sudo(r"awk -F: '$3 >= 500 {print $1}' /etc/passwd", hide=True)
            # rez_out = rez.stdout.splitlines()
            # if rez_out != ['master']:
            #     print(comp + ',' + lus.get_host_ip(comp) + ',' + str(rez_out))

            # проверка ядра на компе
            # rez = conn.sudo('uname -r', hide=True)
            # print(comp + ',' + lus.get_host_ip(comp) + ',' + lus.del_simbols(rez.stdout) + '\n', end='')

            # проверка наличия службы DM
            rez = conn.sudo("systemctl list-unit-files DM.service --no-legend | grep -q DM.service && systemctl is-active DM.service", warn=True, hide=True)
            print(comp + ',' + lus.get_host_ip(comp) + ',' + lus.del_simbols(rez.stdout) + '\n', end='')

            # запуск обновления политик
            # conn.sudo('puppet agent -t', warn=True, hide=True)

            # запуск массового обновления
            # conn.sudo('apt-get update', hide=True)
            # conn.sudo('apt-get dist-upgrade -y', hide=True)
            # conn.sudo('update-kernel -y', hide=True)
            # conn.sudo('remove-old-kernels -y', hide=True)
        except Exception as _err:
            # print(f'--- на компьютере {comp} ошибка {_err} ---')
            print(f'{comp}, ошибка {_err},')
        conn.close()
    return True


def run() -> None:
    # чтение файла с компами
    comp_list = lus.read_file_csv(file_csv)

    print("\033[1;32m" + "Начинаю сбор данных с компьютеров ..." + "\033[0m")
    # Запуск опроса в несколько потоков для скорости
    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as executor:
        results = executor.map(updater, comp_list)
    print("\033[1;32m" + "Обработка данных закончена ..." + "\033[0m")

    # for key, value in comp_dict.items():
    #     print(f'{key},{value}')


if __name__ == '__main__':
    # переменные
    comp_dict = {}

    run()
