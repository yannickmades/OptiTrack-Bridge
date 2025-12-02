from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node

def generate_launch_description():
    server_ip = LaunchConfiguration('server_ip')
    local_ip  = LaunchConfiguration('local_ip')
    rb_name   = LaunchConfiguration('rb_name')
    frame_id  = LaunchConfiguration('frame_id')
    mc_addr   = LaunchConfiguration('multicast_address')
    cmd_port  = LaunchConfiguration('cmd_port')
    data_port = LaunchConfiguration('data_port')

    return LaunchDescription([
        DeclareLaunchArgument('server_ip', default_value='192.168.0.10'),
        DeclareLaunchArgument('local_ip',  default_value='192.168.0.20'),
        DeclareLaunchArgument('rb_name',   default_value='MentorPi'),
        DeclareLaunchArgument('frame_id',  default_value='optitrack_world'),
        DeclareLaunchArgument('multicast_address', default_value='239.255.42.99'),
        DeclareLaunchArgument('cmd_port',  default_value='1510'),
        DeclareLaunchArgument('data_port', default_value='1511'),
        Node(
            package='optitrack_bridge',
            executable='bridge',
            output='screen',
            arguments=[
                '--server-ip', server_ip,
                '--local-ip',  local_ip,
                '--rb-name',   rb_name,
                '--frame-id',  frame_id,
                '--multicast-address', mc_addr,
                '--cmd-port',  cmd_port,
                '--data-port', data_port,
            ]
        )
    ])
