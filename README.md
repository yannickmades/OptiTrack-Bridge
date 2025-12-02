# OptiTrack-Bridge

Dieses Repository dient als Anleitung zur Nutzung der OptiTrack-Bridge. Diese ermöglicht es, die vom OptiTrack-System erfassten Pose-Daten ausgewählter Rigid Bodies als `geometry_msgs/msg/PoseStamped` auf zugehörige Topics in ROS 2 Jazzy zu veröffentlichen. Aktuell werden die Pose-Daten mit einer Frequenz von `10Hz` veröffentlicht. Um dies beliebig zu verändern, kann im Code der `bridge.py`-Datei die Frequenz der Timer in `self.create_timer(<1/neue Frequenz>, self._capture_pose)` und `self.create_timer(<1/neue Frequenz>, self._publish_latest)` angepasst werden.

## Allgemeine Informationen

Zum Abrufen der Daten aus dem NatNet-Datenstream wird das PyPI-Paket `new-natnet-client` verwendet: https://pypi.org/project/new-natnet-client/. Eine einfache globale Installation über `pip` ist nicht möglich, da die systemweite Python-Installation (PEP668) als "externally managed" gekennzeichnet ist. Daher müsste für eine sichere Installation üblicherweise erst eine virtuelle Umgebung (`venv`) angelegt werden. 
Um diesen Einrichtungsschritt zu umgehen, wird das Paket `new-natnet-client` in diesem Repository als eigenes ROS-2-Paket `new_natnet_client` bereitgestellt, wodurch es einfach in einen bestehenden ROS-2-Workspace eingebunden werden kann.   

# Implementierung und Nutzung der OptiTrack-Bridge 

Es wird vorausgesetzt, dass die folgenden Schritte bereits auf dem verwendeten Rechner durchgeführt wurden:

- Ubuntu 24.04 (Linux) ist installiert
- Python 3.12 oder neuer ist installiert
- ROS 2 Jazzy ist installiert
- Es besteht eine Verbindung zum `rmr_tracking_lab`-Netzwerk
- Es liegt ein ROS-2-Workspace mit folgender Ordnerstruktur vor:
```
|-- workspace
    |-- ros2_ws
        |-- build
        |-- install
        |-- log
        |-- src
```

Für die Nutzung der Bridge sind nun noch die folgenden Implementierungsschritte notwendig:

1. [Einstellungen in Motive](#einstellungen-in-motive)
2. [Pakete in den Workspace einbinden](#pakete-in-den-workspace-einbinden)
3. [Testen](#testen)

## Einstellungen in Motive
Der Rechner, der mit dem OptiTrack-System verbunden ist, sollte mit dem `rmr_tracking_lab`-Netzwerk verbunden sein. Auf diesem Rechner muss die Motive-Software geöffnet werden. In Motive muss sichergestellt werden, dass der Streaming-Modus korrekt eingerichtet ist. Dazu muss über den Reiter **View** das **Data Streaming Pane** geöffnet werden. Im **Data Streaming Pane** müssen nun über die drei Punkte in der rechten oberen Ecke die erweiterten Einstellung (**Show Advanced**) geöffnet werden. Dort müssen folgende Einstellungen in der **Optitrack Streaming Engine** gesetzt werden: 
- Broadcast Frame Data: On 
- Local Interface: 192.168.1.100
- Labeled Markers: Off
- Unlabeled Markers: Off
- Asset Markers: Off
- Rigid Bodies: On 
- Up Axis: Y Up
- Remote Trigger: On 
- Transmission Type: Multicast
- Subject Prefix: On
- Visual3D Compatible: Off
- Scale: 1
- Command Port: 1510
- Data Port: 1511
- Multicast Interface: 239.255.42.99
- Multicast as Broadcast: Off

Zudem müssen Rigid Bodies angelegt werden, deren Pose-Daten gestreamt werden sollen. Dazu muss über den Reiter **View** das **Builder Pane** geöffnet werden. Ist dies geöffnet, können im Koordinatensystem mehrere reflektierende Marker mit der Maus markiert werden und im **Builder Pane**, unter Angabe eines beliebigen Namens, als Rigid Body angelegt werden.
Jeder Rigid Body ist mit einer Streaming ID versehen, welche aus dem Menü abgelesen werden kann, das sich beim Anklicken eines Rigid Bodies öffnet.  

## Pakete in den Workspace einbinden
Um die Pakete dem ROS-Workspace hinzuzufügen, müssen lediglich die Ordner `new_natnet_client` und `optitrack_bridge` aus diesem Repo heruntergeladen und im `src`-Ordner des Workspace abgelegt werden. Damit sollte sich folgende finale Ordnerstruktur ergeben:
```
|-- workspace
    |-- ros2_ws
        |-- build
        |-- install
        |-- log
        |-- src
            |-- new_natnet_client
                |-- ...
            |-- optitrack_bridge
                |-- ...
``` 
## Testen
Um die Bridge letztendlich zu testen müssen die folgenden Schritte durchgeführt werden:
- ROS sourcen
```
source /opt/ros/jazzy/setup.bash
```
- In den Ordner `ros2_ws` navigieren
```
cd ~/workspace/ros2_ws 
```
- Die beiden neu hinzugefügten Pakete bauen
```
colcon build --symlink-install --packages-select new_natnet_client optitrack_bridge
```
- Den Workspace sourcen 
```
source install/setup.bash
```
- Die Bridge mit den gewünschten Eingabeparametern starten
```
ros2 run optitrack_bridge bridge --local-ip XXX --rb-ids XXX XXX ...
```
Hierbei muss für die `--local-ip` die IP des eigenen Rechners und für `--rb-ids` eine oder mehrere Streaming IDs der gewünschten Rigid Bodies angegeben werden.  
Bsp.: 
```
ros2 run optitrack_bridge bridge --local-ip 192.168.1.51 --rb-ids 39 41
```

Um zu überprüfen ob die Bridge tatsächlich läuft, muss ein zweites Terminal geöffnet werden. In diesem sollten folgende Schritte durchgeführt werden:
- ROS sourcen
```
source /opt/ros/jazzy/setup.bash
```
- Die Liste aller aktiven Topics aufrufen
```
ros2 topic list
```
Hier sollten nun Topics der Form `/rb_<gewählte Rigid Body ID>/pose` auftauchen.

Um zu bestätigen ob die Datenübertragung funktioniert, kann mit 
```
ros2 topic echo /rb_<gewählte Rigid Body ID>/pose 
```
der Inhalt der Topic eingesehen werden. Dort sollten sowohl die Positionsdaten `x`,`y` und `z`, als auch die Quaternionen-Werte auftauchen. Das Koordinatensystem der Positionsdaten ist an das Koordinatensystem in der grafischen Benutzeroberfläche von OptiTrack angepasst, daher spannen die `x`- und `z`-Koordinate die Grundfläche auf und die Höhe wird durch die `y`-Koordinate beschrieben.